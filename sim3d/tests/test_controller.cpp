// Controller unit tests: the real controller against a simple kinematic fake Hal (no physics, no graphics).
//   xmake run control_tests
#include <cmath>
#include <cstdio>
#include <functional>
#include <string>

#include "control/controller.hpp"

using namespace rl::control;

namespace {

// Kinematic robot: the drive moves at duty x 110 mm/s (minus a sag factor), swivel and fork follow their commands.
// Wired and assembled exactly as designed (polarities +1, horns true, sensors centred); faults are switched in by flag.
class FakeHal : public Hal {
public:
    explicit FakeHal(const Config& c) : cfg(c) {}
    double t = 0, x = 0, z = 0, swivel = 0, swivel_cmd = 0, fork_steps_now = 0, fork_target = 0, fork_rate = 0;
    double duty[2] = {0, 0}, enc = 0, drive_scale = 1.0, h2_slip = 1.0;   // h2_slip < 1: H2's pinion slips
    bool load_on = false, fork_max_broken = false, h2_hall_broken = false, node2_down = false;
    bool rev_o6_no_hw_sensors = false;          // when true, motor_current_a & motor_temp_c return -1 (real DRV8871)
    TmcStatus tmc{};
    double supply = 14.8, motor_temp = 30.0;   // 4S pack, nominal
    double jam_at = 1e9;                       // the pods cannot turn past this angle (something in the way)
    bool jam_solid = false;                    // ... nor turn back
    double servo_us[2] = {0, 0}, servo_stall_s = 0, servo_push_s = 0;   // total / present time a powered servo pushes against the jam
    int load_bay = 0; double load_z = 0;                // where the load rests when not carried
    Config cfg;

    double now_s() const override { return t; }
    void set_drive(Leg leg, double d) override { duty[leg] = d; }
    long drive_encoder(Leg leg) const override { return std::lround(leg == H1 ? enc : enc * h2_slip); }
    double motor_current_a(Leg leg) const override { return rev_o6_no_hw_sensors ? -1.0 : std::abs(duty[leg]) * 0.6; }
    double motor_temp_c(Leg) const override { return rev_o6_no_hw_sensors ? -1.0 : motor_temp; }
    TmcStatus tmc_status() const override { return tmc; }
    void set_servo_us(Leg leg, double us) override {
        servo_us[leg] = us; if (us > 0) swivel_cmd = (us - cfg.servo_us_at_0) / cfg.servo_us_per_pod_deg;
        if (us > 0 && first_pulse_t < 0) first_pulse_t = now_s();
    }
    double first_pulse_t = -1;                               // when the controller first sent a servo pulse
    bool swivel_switch(Leg, int pos) const override { return std::abs(swivel - (pos ? 90.0 : 0.0)) < 3.0; }
    double hall_v(Leg leg, int ic) const override {     // 49E pair over the nearest crossing's magnet
        if (leg == H2 && h2_hall_broken) return 2.5;
        int b = int(std::lround(x / cfg.rack.bay_pitch));
        const double dx = x - cfg.rack.bay_x(b) + (ic == 0 ? -4.0 : 4.0);
        return 2.5 + 1.5 * std::exp(-(dx * dx + z * z) / 36.0);
    }
    void fork_move_to_steps(long s, double rate) override { fork_target = double(s); fork_rate = rate; }
    long fork_steps() const override { return std::lround(fork_steps_now); }
    void fork_set_zero() override { fork_target -= fork_steps_now; fork_steps_now = 0; }
    void fork_set_current(double run_a, double hold_a) override { fork_run_a = run_a; fork_hold_a = hold_a; }
    double fork_run_a = -1, fork_hold_a = -1;
    double fork_mm() const { return fork_steps_now / cfg.fork.steps_per_mm(); }
    bool fork_home_switch() const override { return fork_mm() <= 0.5; }
    bool fork_max_switch() const override { return !fork_max_broken && fork_mm() >= cfg.rack.fork_reach - 0.5; }
    double load_cell_raw_g() const override { return load_on ? 500.0 : 0.0; }
    double supply_v() const override { return supply; }
    bool node_ok(int n) const override { return !(n == 2 && node2_down); }

    void tick(double dt) {
        t += dt;
        const double d = duty[0] * duty[1] > 0 ? 0.5 * (duty[0] + duty[1]) : 0.0;   // opposed / idle worms bind
        double v = d * 110.0 * drive_scale;
        bool horiz = swivel > 45;
        if (std::abs(swivel - swivel_cmd) < 0.01) {
            if (!horiz && z + v * dt < 0) v = -z / dt;    // rail bottom
            if (horiz) x += v * dt; else z += v * dt;
            enc += v * dt * cfg.drive.counts_per_mm();
        }
        const bool powered = servo_us[0] > 0 || servo_us[1] > 0;
        double turn = powered ? std::clamp(swivel_cmd - swivel, -200 * dt, 200 * dt) : 0.0;
        if (swivel >= jam_at && (turn > 0 || jam_solid)) turn = 0;
        swivel += turn;
        servo_push_s = powered && turn == 0 && std::abs(swivel_cmd - swivel) > 1.0 ? servo_push_s + dt : 0.0;
        if (servo_push_s > 0) servo_stall_s += dt;
        fork_steps_now += std::clamp(fork_target - fork_steps_now, -fork_rate * dt, fork_rate * dt);
        // load: picked when the tines are in and the robot lifts above the rest height; placed on the way down
        bool tines_in = fork_mm() > cfg.rack.fork_reach - 2;
        bool at_bay = std::abs(x - cfg.rack.bay_x(load_bay)) < 1.0;
        if (!load_on && tines_in && at_bay && z > load_z + 2 && z < load_z + 15) load_on = true;
        if (load_on && tines_in) {
            for (int b = 0; b < cfg.rack.bays; ++b)
                for (double s : cfg.rack.shelves_z)
                    if (std::abs(x - cfg.rack.bay_x(b)) < 1.0 && std::abs(z - s) < 1.0 && z < s + 2) {
                        load_on = false; load_bay = b; load_z = s;
                    }
        }
    }
};

bool run(Controller& c, FakeHal& h, double seconds, const std::function<bool()>& until) {
    for (double s = 0; s < seconds; s += 0.002) {
        h.tick(0.002);
        c.step();
        if (until()) return true;
    }
    return false;
}

int failures = 0;
void check(bool ok, const std::string& what) {
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what.c_str());
    if (!ok) ++failures;
}

}  // namespace

int main() {
    Config cfg;
    {   // 1. the demo cycle completes: pick bay 0 shelf 1 -> place bay 1 shelf 2 -> back
        FakeHal h(cfg);
        Controller c(h, cfg);
        c.home();
        c.run_demo_cycle(false);
        bool done = run(c, h, 300, [&] { return c.idle() || c.status().mode == "fault"; });
        auto st = c.status();
        check(done && st.mode == "idle", "demo cycle finishes without a fault (" + st.fault + ")");
        check(st.tasks_done == 5, "home + 4 tasks done: " + std::to_string(st.tasks_done));
        check(h.load_bay == 0 && std::abs(h.load_z - cfg.rack.shelves_z[0]) < 1, "load is back on bay 0 shelf 1");
        check(std::abs(h.x) < 1 && std::abs(h.z) < 1 + cfg.rack.pick_lift, "robot ends near bay 0, low");
    }
    {   // 2. a drive that cannot move the robot (overloaded motor) is detected as a stall
        FakeHal h(cfg);
        h.drive_scale = 0.0;
        Controller c(h, cfg);
        c.go_to(0, 2);
        run(c, h, 30, [&] { return c.status().mode == "fault"; });
        check(c.status().fault.find("DRV-101") != std::string::npos, "stalled drive raises a fault: " + c.status().fault);
    }
    {   // 3. a fork that loses steps (reach switch never made) raises a fault instead of lifting blind
        FakeHal h(cfg);
        h.fork_max_broken = true;
        Controller c(h, cfg);
        c.pick(0, 0);
        run(c, h, 60, [&] { return c.status().mode == "fault"; });
        check(c.status().fault.find("FRK-402") != std::string::npos, "missing reach switch raises a fault: " + c.status().fault);
    }
    {   // 4. travelling to the other bay swivels only on the crossings, and leaves crossing angles consistent
        FakeHal h(cfg);
        Controller c(h, cfg);
        c.go_to(1, 3);
        bool done = run(c, h, 120, [&] { return c.idle() || c.status().mode == "fault"; });
        auto st = c.status();
        check(done && st.mode == "idle" && std::abs(h.x - cfg.rack.bay_x(1)) < 1 && std::abs(h.z - cfg.rack.shelves_z[3]) < 1,
              "go to bay 1 shelf 4 arrives (" + st.fault + ")");
        check(st.crossing_deg[0] == 90 && st.crossing_deg[1] == 0, "bay 0 crossing left at 90 deg, bay 1 at 0 deg");
    }
    {   // 5. one leg's pinion slipping shows as the two encoders disagreeing
        FakeHal h(cfg);
        h.h2_slip = 0.9;
        Controller c(h, cfg);
        c.go_to(0, 3);
        run(c, h, 60, [&] { return c.status().mode == "fault"; });
        check(c.status().fault.find("DRV-102") != std::string::npos, "H1 / H2 encoder mismatch raises a fault: " + c.status().fault);
    }
    {   // 6. a swivel needs both legs parked: with H2's Hall sensor dead the controller refuses
        FakeHal h(cfg);
        h.h2_hall_broken = true;
        Controller c(h, cfg);
        c.go_to(1, 0);
        run(c, h, 60, [&] { return c.status().mode == "fault"; });
        check(c.status().fault.find("H2 does not see") != std::string::npos, "missing H2 Hall sensor is named in the fault: " + c.status().fault);
    }
    {   // 7. power-on self-test passes on a healthy robot, and its report says so
        FakeHal h(cfg);
        Controller c(h, cfg);
        c.self_test();
        run(c, h, 10, [&] { return c.idle() || c.status().mode == "fault"; });
        const auto& st = c.self_test_result();
        bool all = st.ran;
        std::string bad;
        for (const auto& it : st.items) if (!it.pass && it.name != "calibration") { all = false; bad += it.name + "; "; }
        check(all && c.status().mode == "idle", "self-test passes on a healthy robot (" + bad + c.status().fault + ")");
        const std::string js = c.report_json("test");
        check(js.find("\"racklift5.diag/1\"") != std::string::npos && js.find("CAL-801") != std::string::npos,
              "report JSON has the schema and the not-calibrated warning");
    }
    {   // 8. self-test names a missing bus node and a low supply
        FakeHal h(cfg);
        h.node2_down = true;
        h.supply = 12.4;                                   // 4S pack nearly flat (below 13.2 V)
        Controller c(h, cfg);
        c.self_test();
        run(c, h, 10, [&] { return c.idle() || c.status().mode == "fault"; });
        bool bus = false, pwr = false;
        for (const auto& d : c.dtcs()) { bus = bus || d.code == "BUS-501"; pwr = pwr || d.code == "PWR-601"; }
        check(bus && pwr && c.status().fault.find("BUS-501") != std::string::npos, "self-test raises BUS-501 (fault) + PWR-601: " + c.status().fault);
    }
    {   // 9. a hot motor pauses the next drive (DRV-140) instead of cooking it
        FakeHal h(cfg);
        h.motor_temp = 80.0;
        Controller c(h, cfg);
        c.go_to(0, 1);
        run(c, h, 3, [&] { return false; });
        bool hot = false;
        for (const auto& d : c.dtcs()) hot = hot || d.code == "DRV-140";
        check(hot && std::abs(h.z) < 1.0, "hot motor: DRV-140 and the robot waits");
        h.motor_temp = 50.0;
        bool done = run(c, h, 60, [&] { return c.idle() || c.status().mode == "fault"; });
        check(done && std::abs(h.z - cfg.rack.shelves_z[1]) < 1.0, "cooled down: the move finishes");
    }
    for (bool solid : {false, true}) {   // 10. a jammed swivel must not leave the servos pushing (3 A each: the 6 V converter overheats)
        const std::string kind = solid ? "solid jam" : "one-way jam";
        FakeHal h(cfg);
        h.jam_at = 30.0;
        h.jam_solid = solid;
        Controller c(h, cfg);
        c.go_to(1, 0);
        run(c, h, 60, [&] { return c.status().mode == "fault"; });
        check(c.status().fault.find("SWV-201") != std::string::npos, kind + " raises a fault: " + c.status().fault);
        run(c, h, 60, [&] { return false; });              // nobody presses anything for a minute
        char buf[96];
        std::snprintf(buf, sizeof buf, ": servos pushed %.1f s in total, still pushing: %s", h.servo_stall_s, h.servo_push_s > 0 ? "YES" : "no");
        check(h.servo_push_s == 0 && h.servo_stall_s < 4.0, kind + buf);
        if (!solid) check(std::abs(h.swivel) < 3.0, "one-way jam: the legs went back to where they came from");
    }
    {   // 11. after a jam the next swivel waits for the servos and the converter to cool, then works
        FakeHal h(cfg);
        h.jam_at = 30.0;
        Controller c(h, cfg);
        c.go_to(1, 0);
        run(c, h, 60, [&] { return c.status().mode == "fault"; });
        const double t_jam = h.t;
        h.jam_at = 1e9;                                     // the operator frees it, presses RESET and tries again at once
        c.clear_fault();
        c.go_to(1, 0);
        run(c, h, 120, [&] { return h.swivel > 45.0; });
        const double waited = h.t - t_jam;
        const bool done = run(c, h, 120, [&] { return c.idle() || c.status().mode == "fault"; });
        char buf[96];
        std::snprintf(buf, sizeof buf, "after a jam the next swivel waits (%.0f s) and then finishes", waited);
        check(waited > 25.0 && done && c.status().mode == "idle", buf);
    }
    {   // 12. STOP during a jammed swivel also releases the servos
        FakeHal h(cfg);
        h.jam_at = 30.0;
        Controller c(h, cfg);
        c.go_to(1, 0);
        run(c, h, 60, [&] { return h.servo_push_s > 0.3; });
        c.stop();
        run(c, h, 10, [&] { return false; });
        check(h.servo_push_s == 0, "STOP during a jam releases the servos");
    }
    {   // 13. the battery runs low while a load is on board: put it down, park at the bottom, refuse the rest, recover when charged
        FakeHal h(cfg);
        Controller c(h, cfg);
        c.home();
        c.run_demo_cycle(true);                            // would go on for ever
        run(c, h, 120, [&] { return c.status().carrying && c.status().task.find("place") == 0; });
        h.supply = 13.0;
        const bool idle = run(c, h, 120, [&] { return c.idle() || c.status().mode == "fault"; });
        bool dtc = false;
        for (const auto& d : c.dtcs()) dtc = dtc || (d.code == "PWR-602" && d.active);
        check(idle && dtc && c.status().mode == "idle" && !h.load_on, "low battery: PWR-602, the load is put down, then the robot stops by itself");
        check(std::abs(h.z) < 1.0 && std::abs(h.swivel) < 3.0 && h.fork_mm() < 1.0, "low battery: parked at the bottom, legs straight, fork in");
        const double x0 = h.x;
        c.go_to(1, 2);
        run(c, h, 20, [&] { return false; });
        check(std::abs(h.z) < 1.0 && std::abs(h.x - x0) < 1.0 && c.idle(), "low battery: a new job is refused");
        h.supply = 16.0;                                   // charged
        run(c, h, 15, [&] { return false; });
        c.go_to(1, 2);
        run(c, h, 120, [&] { return c.idle() || c.status().mode == "fault"; });
        check(!c.low_battery() && std::abs(h.z - cfg.rack.shelves_z[2]) < 1.0, "charged again: jobs are accepted");
    }
    {   // 14. a short dip (a servo starting) is not a low battery
        FakeHal h(cfg);
        Controller c(h, cfg);
        c.go_to(0, 2);
        run(c, h, 1.0, [&] { return false; });
        h.supply = 12.5;
        run(c, h, 0.3, [&] { return false; });
        h.supply = 14.8;
        run(c, h, 60, [&] { return c.idle() || c.status().mode == "fault"; });
        check(!c.low_battery() && std::abs(h.z - cfg.rack.shelves_z[2]) < 1.0, "a 0.3 s dip to 12.5 V does not stop the robot");
    }
    {   // 15. power-up (REV O6 findings): stepper current capped, servos limp, no pulse while the 6 V rail settles
        Config c2 = cfg; c2.fork.run_current_a = 1.7;          // a wrong setting: the controller must still cap it
        FakeHal h(c2);
        const double t0 = h.now_s();
        Controller c(h, c2);
        check(h.fork_run_a > 0 && h.fork_run_a <= ForkConfig::max_current_a + 1e-9,
              "stepper current capped at " + std::to_string(ForkConfig::max_current_a) + " A (asked 1.7): " + std::to_string(h.fork_run_a));
        check(h.servo_us[0] == 0 && h.servo_us[1] == 0, "servos limp at power-up");
        c.go_to(1, 3);                                          // needs a swivel straight away
        run(c, h, 120, [&] { return c.idle() || c.status().mode == "fault"; });
        check(h.first_pulse_t < 0 || h.first_pulse_t - t0 >= c2.startup_hold_s - 1e-6,
              "no servo pulse in the first " + std::to_string(c2.startup_hold_s) + " s: first at " + std::to_string(h.first_pulse_t - t0) + " s");
        Config c3 = cfg; FakeHal h3(c3); Controller c3c(h3, c3);
        check(std::abs(h3.fork_run_a - 1.0) < 1e-9 && std::abs(h3.fork_hold_a - 0.5) < 1e-9, "default stepper current 1.0 A run / 0.5 A hold");
    }
    {   // 16. REV O6 virtual current & thermal estimator: works with NO hardware current sense or motor NTC (-1.0)
        FakeHal h(cfg);
        h.rev_o6_no_hw_sensors = true;
        Controller c(h, cfg);
        c.self_test();
        c.go_to(1, 2);
        bool done = run(c, h, 180, [&] { return c.idle() || c.status().mode == "fault"; });
        const auto bt = c.board_thermal();
        check(done && c.status().mode == "idle", "REV O6 (no HW current/NTC): self-test + go_to finish cleanly (" + c.status().fault + ")");
        check(c.health().peak_current_a[0] > 0.1 && bt.hottest_c > 26.0,
              "REV O6 virtual estimator tracks current (" + std::to_string(c.health().peak_current_a[0]) + " A) & board heat (" + std::to_string(bt.hottest_c) + " C)");
        // Standalone thermal estimator sanity: sustained 4 A on 6 V rail heats D2 past its 125 C limit (still air)
        ThermalEstimator te(25.0);
        BoardPowerInput heavy;
        heavy.vbat_v = 14.8;
        heavy.servo_powered[0] = heavy.servo_powered[1] = true;
        heavy.servo_jammed[0] = heavy.servo_jammed[1] = true;
        for (int k = 0; k < 400; ++k) te.step(1.0, heavy);
        check(te.part_c(ThermalEstimator::P_D2) > 125.0 && te.summary().over_limit,
              "virtual thermal estimator flags D2 over 125 C under sustained double servo jam (" + std::to_string(te.part_c(ThermalEstimator::P_D2)) + " C)");
    }
    {   // 17. TMC2209 UART diagnostics: 120 C OTPW warns (FRK-410), 143 C OT stops the fork with Fault (FRK-411)
        FakeHal h(cfg);
        Controller c(h, cfg);
        c.go_to(0, 1);
        h.tmc.otpw = true; h.tmc.ot_level_c = 120;
        run(c, h, 0.5, [&] { return false; });
        bool w410 = false;
        for (const auto& d : c.dtcs()) w410 = w410 || (d.code == "FRK-410" && d.active);
        check(w410 && c.status().mode != "fault", "TMC2209 OTPW (>=120 C) logs FRK-410 warning without stopping");
        h.tmc.ot = true; h.tmc.ot_level_c = 143;
        run(c, h, 0.2, [&] { return c.status().mode == "fault"; });
        check(c.status().mode == "fault" && c.status().fault.find("FRK-411") != std::string::npos,
              "TMC2209 OT (>=143 C) raises FRK-411 fault and stops fork: " + c.status().fault);
    }
    {   // 18. REV O6 on-board bus self-test names PCA9685 / MCP23017 / TMC2209 on BUS-501
        FakeHal h(cfg);
        h.node2_down = true;
        Controller c(h, cfg);
        c.self_test();
        run(c, h, 10, [&] { return c.idle() || c.status().mode == "fault"; });
        check(c.status().fault.find("BUS-501") != std::string::npos && c.status().fault.find("MCP23017") != std::string::npos,
              "BUS-501 names MCP23017 (I2C) on REV O6: " + c.status().fault);
    }
    std::printf("\n%s (%d failed)\n", failures ? "TESTS FAILED" : "ALL TESTS PASSED", failures);
    return failures ? 1 : 0;
}
