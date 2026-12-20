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
class FakeHal : public Hal {
public:
    explicit FakeHal(const Config& c) : cfg(c) {}
    double t = 0, x = 0, z = 0, swivel = 0, swivel_cmd = 0, fork_steps_now = 0, fork_target = 0, fork_rate = 0;
    double duty = 0, enc = 0, drive_scale = 1.0, h2_slip = 1.0;   // h2_slip < 1: H2's pinion slips
    bool load_on = false, fork_max_broken = false, h2_hall_broken = false;
    int load_bay = 0; double load_z = 0;                // where the load rests when not carried
    Config cfg;

    double now_s() const override { return t; }
    void set_drive(double d) override { duty = d; }
    long drive_encoder(Leg leg) const override { return std::lround(leg == H1 ? enc : enc * h2_slip); }
    void set_swivel_deg(double d) override { swivel_cmd = d; }
    void fork_move_to_steps(long s, double rate) override { fork_target = double(s); fork_rate = rate; }
    long fork_steps() const override { return std::lround(fork_steps_now); }
    void fork_set_zero() override { fork_target -= fork_steps_now; fork_steps_now = 0; }
    double fork_mm() const { return fork_steps_now / cfg.fork.steps_per_mm(); }
    bool fork_home_switch() const override { return fork_mm() <= 0.5; }
    bool fork_max_switch() const override { return !fork_max_broken && fork_mm() >= cfg.rack.fork_reach - 0.5; }
    bool parked() const {
        for (int b = 0; b < cfg.rack.bays; ++b)
            if (std::abs(x - cfg.rack.bay_x(b)) < 1.5 && std::abs(z) < 1.5) return true;
        return false;
    }
    bool crossing_hall(Leg leg) const override { return parked() && !(leg == H2 && h2_hall_broken); }
    double load_cell_g() const override { return load_on ? 500.0 : 0.0; }

    void tick(double dt) {
        t += dt;
        double v = duty * 110.0 * drive_scale;
        bool horiz = swivel > 45;
        if (std::abs(swivel - swivel_cmd) < 0.01) {
            if (horiz) x += v * dt; else z += v * dt;
            enc += v * dt * cfg.drive.counts_per_mm();
        }
        swivel += std::clamp(swivel_cmd - swivel, -200 * dt, 200 * dt);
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
        check(c.status().fault.find("stall") != std::string::npos, "stalled drive raises a fault: " + c.status().fault);
    }
    {   // 3. a fork that loses steps (reach switch never made) raises a fault instead of lifting blind
        FakeHal h(cfg);
        h.fork_max_broken = true;
        Controller c(h, cfg);
        c.pick(0, 0);
        run(c, h, 60, [&] { return c.status().mode == "fault"; });
        check(c.status().fault.find("reach switch") != std::string::npos, "missing reach switch raises a fault: " + c.status().fault);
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
        check(c.status().fault.find("encoders disagree") != std::string::npos, "H1 / H2 encoder mismatch raises a fault: " + c.status().fault);
    }
    {   // 6. a swivel needs both legs parked: with H2's Hall sensor dead the controller refuses
        FakeHal h(cfg);
        h.h2_hall_broken = true;
        Controller c(h, cfg);
        c.go_to(1, 0);
        run(c, h, 60, [&] { return c.status().mode == "fault"; });
        check(c.status().fault.find("only H1") != std::string::npos, "missing H2 Hall sensor is named in the fault: " + c.status().fault);
    }
    std::printf("\n%s (%d failed)\n", failures ? "TESTS FAILED" : "ALL TESTS PASSED", failures);
    return failures ? 1 : 0;
}
