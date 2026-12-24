// Self-test and CALIBRATE for control::Controller (see controller.hpp, docs/plans/calibration-diagnostics.md).
//
// CALIBRATE starts with the robot parked on bay 0's crossings at the bottom of the rail, pods at 0 deg, the reference
// load (Config::cal_ref_load_g) on bay 0 shelf 1, and assumes nothing else - motors and encoders may be wired either
// way round, servo horns fitted at any spline, Hall magnets slightly off, pinions slightly off size:
//   1 polarity   pulse the four motor-direction combinations: only "both up" can move the robot (opposed worm motors
//                bind, "both down" is blocked by the rail end); the encoders' signs come from that move
//   2 Hall       the 49E difference of each leg, resting on the crossing centre (the rail bottom)
//   3 servos     step each servo away from its hard stop until its P09 0-deg switch opens, then towards 90 deg until
//                the 90-deg switch closes; end points = those edges -/+ the switch window
//   4 travel     swivel to 90, travel the exact bay pitch (358.14 mm), scan bay 1's crossing with the 49E pair to
//                find its true centre (and the sensor slope): counts / mm per encoder, no-load motor currents
//   5 fork       steps from the home switch to the reach switch: steps / mm
//   6 load cell  tare with an empty fork, span with the reference load picked from bay 0 shelf 1
// Every item writes a line into the calibration certificate; a failed item raises CAL-803 (or CAL-802 for a servo
// horn too far off) and stops.
#include <algorithm>
#include <cmath>
#include <cstdio>

#include "control/controller.hpp"

namespace rl::control {

namespace {
std::string fmt(const char* f, double a = 0, double b = 0, double c = 0, double d = 0) {
    char buf[200];
    std::snprintf(buf, sizeof buf, f, a, b, c, d);
    return buf;
}
constexpr double PULSE_S = 0.15, GAP_S = 0.25, PULSE_DUTY = 0.6, MOVED_COUNTS = 30;
constexpr double SWITCH_WINDOW_DEG = 3.0, SERVO_STEP_US = 4.0, SERVO_DWELL_S = 0.04;
// 4S Li-ion pack: 16.8 V full, ~13.2 V nearly empty (3.3 V a cell); outside this the pack is flat or the reading is wrong
constexpr double SUPPLY_MIN_V = 13.2, SUPPLY_MAX_V = 17.2;
}  // namespace

void Controller::plan_calibrate() {
    const auto& R = cfg_.rack;
    steps_.push_back({Step::CalStart, 0, "check the robot is parked on bay 0"});
    steps_.push_back({Step::CalPolarity, 0, "find motor and encoder directions"});
    steps_.push_back({Step::CalHall, 0, "read the crossing sensors at the centre"});
    steps_.push_back({Step::CalServo, 0, "find the servo end points (P09 switches)"});
    steps_.push_back({Step::CalTravelStart, 0, "start the travel calibration"});
    steps_.push_back({Step::Swivel, 90, "swivel legs to 90 deg"});
    steps_.push_back({Step::Drive, R.bay_x(1) - 6.0, "travel to bay 1 (measuring)"});
    steps_.push_back({Step::CalScan, 0, "scan bay 1's crossing (49E)"});
    steps_.push_back({Step::CalCounts, 0, "counts per mm and motor baselines"});
    steps_.push_back({Step::Drive, R.bay_x(0), "travel back to bay 0"});
    steps_.push_back({Step::Centre, 0, "centre on bay 0's crossings"});
    steps_.push_back({Step::Swivel, 0, "swivel legs to 0 deg"});
    steps_.push_back({Step::ForkHome, 0, "home the forklift"});
    steps_.push_back({Step::CalForkSpan, 0, "fork: steps from home to reach"});
    steps_.push_back({Step::ForkHome, 0, "home the forklift"});
    steps_.push_back({Step::CalTare, 0, "load cell: tare (empty)"});
    steps_.push_back({Step::Fork, R.fork_reach, "tines under the reference load"});
    steps_.push_back({Step::Drive, R.shelves_z[0] + R.pick_lift, "lift the reference load"});
    steps_.push_back({Step::Fork, 0.0, "retract with the reference load"});
    steps_.push_back({Step::CalSpan, 0, "load cell: span (reference load)"});
    steps_.push_back({Step::Fork, R.fork_reach, "tines out over the shelf"});
    steps_.push_back({Step::Drive, R.shelves_z[0], "set the reference load down"});
    steps_.push_back({Step::Fork, 0.0, "retract empty"});
    steps_.push_back({Step::CalFinish, 0, "store the calibration"});
}

bool Controller::run_cal_step(Step& s, bool first) {
    const auto& R = cfg_.rack;
    const double t = hal_.now_s();
    const Leg L[2] = {H1, H2};
    auto item = [&](const std::string& name, bool pass, const std::string& detail) {
        cal_.items.push_back({name, pass, detail});
        ++report_ver_;
    };
    switch (s.kind) {
    // ------------------------------------------------------------------ self-test
    case Step::SelfTestRun: {
        if (first) {
            st_ = SelfTest{};
            for (int i = 0; i < 2; ++i) cal_raw0_[i] = double(hal_.drive_encoder(L[i]));
            // immediate checks: REV O6 on-board digital buses (PCA9685 I2C, MCP23017 I2C, TMC2209 UART)
            std::string missing;
            for (int n = 1; n <= 3; ++n)
                if (!hal_.node_ok(n)) missing += std::string(missing.empty() ? "" : ", ") +
                    (n == DevPca9685 ? "PCA9685 (I2C)" : n == DevMcp23017 ? "MCP23017 (I2C)" : "TMC2209 (UART)");
            st_.items.push_back({"on-board buses (I2C/UART)", missing.empty(),
                                 missing.empty() ? "PCA9685, MCP23017, TMC2209 answer" : "no answer from: " + missing});
            const TmcStatus tmc = hal_.tmc_status();
            st_.items.push_back({"TMC2209 UART thermal", tmc.uart_ok && !tmc.ot,
                                 !tmc.uart_ok ? "no UART answer" : tmc.ot ? "OT shutdown active" : tmc.otpw ? "OTPW >= 120 C" : "OK (< 120 C)"});
            const double v = hal_.supply_v();
            st_.items.push_back({"supply voltage", v > SUPPLY_MIN_V && v < SUPPLY_MAX_V, fmt("%.2f V", v)});
            bool hall_ok = true;
            std::string hall_detail;
            for (int i = 0; i < 2; ++i)
                for (int ic = 0; ic < 2; ++ic) {
                    const double hv = hal_.hall_v(L[i], ic);
                    hall_ok = hall_ok && hv > 0.3 && hv < 4.7;
                    hall_detail += std::string(i == 0 ? "H1" : "H2") + (ic == 0 ? "A " : "B ") + fmt("%.2f V  ", hv);
                }
            st_.items.push_back({"crossing Hall sensors (49E)", hall_ok, hall_detail});
            bool sw_ok = true;
            std::string sw_detail;
            for (int i = 0; i < 2; ++i) {
                const bool a = hal_.swivel_switch(L[i], 0), b = hal_.swivel_switch(L[i], 1);
                sw_ok = sw_ok && (a != b);
                sw_detail += std::string(i == 0 ? "H1 " : "  H2 ") + (a && b ? "both" : a ? "0 deg" : b ? "90 deg" : "none");
            }
            st_.items.push_back({"swivel end-stop switches (A3144)", sw_ok, sw_detail});
            const bool fh = hal_.fork_home_switch(), fm = hal_.fork_max_switch();
            st_.items.push_back({"fork limit switches", !(fh && fm), std::string("home ") + (fh ? "closed" : "open") + ", reach " + (fm ? "closed" : "open")});
            const double lc = hal_.load_cell_raw_g();
            st_.items.push_back({"load cell (HX711)", std::abs(lc) < 6000.0, fmt("raw %.0f g", lc)});
            st_.items.push_back({"calibration", cal_.valid, cal_.valid ? fmt("calibrated at t = %.0f s", cal_.time_s) : "nominal values (run CALIBRATE)"});
            s.phase = 1;
            step_t0_ = t;
            return false;
        }
        if (s.phase == 1) {                                    // encoders quiet while standing (after 0.2 s to settle)
            if (t - step_t0_ < 0.2) { for (int i = 0; i < 2; ++i) cal_raw0_[i] = double(hal_.drive_encoder(L[i])); return false; }
            if (t - step_t0_ < 0.5) return false;
            double d[2];
            for (int i = 0; i < 2; ++i) d[i] = std::abs(double(hal_.drive_encoder(L[i])) - cal_raw0_[i]);
            st_.items.push_back({"encoders quiet at rest", d[0] < 3 && d[1] < 3, fmt("H1 %.0f, H2 %.0f counts in 0.3 s", d[0], d[1])});
            const bool can_pulse = axis_ == Axis::Vertical && z_ < R.climb_max - 30.0;
            s.phase = can_pulse ? 2 : 4;
            if (!can_pulse) st_.items.push_back({"drive pulse", true, "skipped (not on a vertical rail)"});
            for (int i = 0; i < 2; ++i) { cal_raw0_[i] = leg_mm(i); acc_[i] = 0; }
            step_t0_ = t;
            return false;
        }
        if (s.phase == 2) {                                    // short pulse up, verifying DRV8871 motion via encoders (+ estimated current)
            for (int i = 0; i < 2; ++i) acc_[i] = std::max(acc_[i], effective_motor_current_a(i));
            if (t - step_t0_ < 0.2) { drive_out(PULSE_DUTY); return false; }
            drive_out(0.0);
            double mv[2];
            for (int i = 0; i < 2; ++i) mv[i] = leg_mm(i) - cal_raw0_[i];
            const bool drv_ok = (std::abs(mv[0]) > 0.2 && std::abs(mv[1]) > 0.2) || (acc_[0] > 0.05 && acc_[1] > 0.05);
            st_.items.push_back({"drive motors (DRV8871)", drv_ok,
                                 fmt("H1 %+.1f mm (est %.2f A), H2 %+.1f mm (est %.2f A)", mv[0], acc_[0], mv[1], acc_[1])});
            if (cal_.valid) {
                const bool dir_ok = mv[0] > 0.2 && mv[1] > 0.2;
                st_.items.push_back({"drive direction", dir_ok, fmt("H1 %+.1f mm, H2 %+.1f mm on an up pulse", mv[0], mv[1])});
            } else {                                           // wiring unknown until CALIBRATE: report, do not judge
                st_.items.push_back({"drive direction", true, fmt("not calibrated: H1 %+.1f mm, H2 %+.1f mm on a nominal up pulse", mv[0], mv[1])});
            }
            s.phase = 3;
            step_t0_ = t;
            return false;
        }
        if (s.phase == 3) {                                    // back to where it started
            const double back = 0.5 * (leg_mm(0) - cal_raw0_[0] + leg_mm(1) - cal_raw0_[1]);
            const bool timed = !cal_.valid || t - step_t0_ > 0.6;
            if (cal_.valid ? (back > 0.05 && !timed) : t - step_t0_ < 0.2) { drive_out(cal_.valid ? -0.35 : -PULSE_DUTY); return false; }
            drive_out(0.0);
            s.phase = 4;
            return false;
        }
        // finish: record, then raise DTCs (warnings first: a Fault stops the robot)
        st_.ran = true;
        st_.time_s = t;
        ++report_ver_;
        const struct { const char* item; const char* code; } map[] = {
            {"calibration", "CAL-801"}, {"supply voltage", "PWR-601"}, {"encoders quiet at rest", "DRV-103"},
            {"on-board buses (I2C/UART)", "BUS-501"}, {"TMC2209 UART thermal", "FRK-411"},
            {"crossing Hall sensors (49E)", "HAL-303"}, {"swivel end-stop switches (A3144)", "SWV-202"},
            {"fork limit switches", "FRK-401"}, {"load cell (HX711)", "LDC-701"}, {"drive motors (DRV8871)", "DRV-104"},
            {"drive direction", "DRV-105"}};
        for (const auto& m : map)
            for (const auto& it : st_.items)
                if (it.name == m.item && !it.pass) raise(m.code, "self-test: " + it.detail);
        return fault_.empty();
    }
    // ------------------------------------------------------------------ calibration
    case Step::CalStart: {
        if (!hall_present(0) || !hall_present(1)) {
            raise("CAL-803", "CALIBRATE needs the robot parked on bay 0's crossings at the bottom of the rail");
            return false;
        }
        cal_.valid = false;
        cal_.items.clear();
        for (int i = 0; i < 2; ++i) {
            cal_.motor_pol[i] = cal_.enc_pol[i] = 1;
            cal_.counts_per_mm[i] = cfg_.drive.counts_per_mm();
            hal_.set_servo_us(L[i], 0.0);                     // servos limp until their end points are known
        }
        servos_on_ = false;
        axis_ = Axis::Vertical;
        swivel_ = 0;
        rezero(0.0, 0.0);
        combo_ = 0;
        return true;
    }
    case Step::CalPolarity: {
        // 1) pulse the four direction combinations: the two pinions share one rack, so only "both the same way" can
        //    move the robot (opposed self-locking worms bind). That leaves a pair A / -A, one up, one down.
        // 2) tell which is up with the rail bottom, a hard stop: drive A for 0.5 s, then -A for 1 s. The down one runs
        //    into the bottom and its encoders stop while it is still driven; the up one keeps moving.
        static constexpr int combos[4][2] = {{1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
        auto& moved = pol_moved_;
        auto& stalled = pol_amps_;                             // [0] A stalled, [1] -A stalled (1 / 0)
        if (first) { combo_ = 0; s.phase = 0; step_t0_ = t; }
        const double dt = t - step_t0_;
        if (combo_ < 4) {
            if (s.phase == 0) {                                // start a pulse
                for (int i = 0; i < 2; ++i) cal_raw0_[i] = double(hal_.drive_encoder(L[i]));
                s.phase = 1;
            }
            if (dt < PULSE_S) {
                for (int i = 0; i < 2; ++i) hal_.set_drive(L[i], PULSE_DUTY * combos[combo_][i]);
                return false;
            }
            for (int i = 0; i < 2; ++i) hal_.set_drive(L[i], 0.0);
            if (dt < PULSE_S + GAP_S) return false;
            for (int i = 0; i < 2; ++i) moved[combo_][i] = double(hal_.drive_encoder(L[i])) - cal_raw0_[i];
            ++combo_;
            s.phase = 0;
            step_t0_ = t;
            return false;
        }
        if (combo_ == 4) {                                     // the moving pair
            int a = -1;
            for (int c = 0; c < 4 && a < 0; ++c)
                if (std::abs(moved[c][0]) > MOVED_COUNTS && std::abs(moved[c][1]) > MOVED_COUNTS) a = c;
            if (a < 0) { raise("CAL-803", "no motor direction moved the robot (jam, dead driver or a motor unplugged)"); return false; }
            combo_ = 10 + a;                                   // 10 + index of A
            s.phase = 0;
            stalled[0] = stalled[1] = 0;
            acc_[0] = double(hal_.drive_encoder(H1)); acc_[1] = double(hal_.drive_encoder(H2)); acc_[2] = t; acc_[3] = t;
            step_t0_ = t;
            return false;
        }
        const int a = combo_ - 10;
        if (s.phase <= 1) {                                    // phase 0: A for 0.5 s, phase 1: -A for 1 s
            const double sign = s.phase == 0 ? 1.0 : -1.0, len = s.phase == 0 ? 0.5 : 1.0;
            if (dt < len) {
                for (int i = 0; i < 2; ++i) hal_.set_drive(L[i], 0.9 * sign * combos[a][i]);
                if (t - acc_[2] >= 0.01) {                     // moving = >= 3 counts per 10 ms on both encoders
                    const double e0 = double(hal_.drive_encoder(H1)), e1 = double(hal_.drive_encoder(H2));
                    if (std::abs(e0 - acc_[0]) >= 3 && std::abs(e1 - acc_[1]) >= 3) acc_[3] = t;
                    acc_[0] = e0; acc_[1] = e1; acc_[2] = t;
                }
                if (dt > 0.1 && t - acc_[3] > 0.12) stalled[s.phase] = 1;   // driven, not moving: at the rail bottom
                return false;
            }
            for (int i = 0; i < 2; ++i) hal_.set_drive(L[i], 0.0);
            ++s.phase;
            step_t0_ = t;
            acc_[3] = t;
            return false;
        }
        if (s.phase == 2) {                                    // decide
            if (stalled[0] == stalled[1]) {
                raise("CAL-803", stalled[0] ? "the robot stalls both ways (jam or overload)" : "no rail-bottom stop found (not parked at the bottom?)");
                return false;
            }
            const double up = stalled[0] ? -1.0 : 1.0;         // A stalled -> A is down
            for (int i = 0; i < 2; ++i) {
                cal_.motor_pol[i] = int(up) * combos[a][i];
                cal_.enc_pol[i] = (moved[a][i] > 0 ? 1 : -1) * int(up);
            }
            item("motor + encoder direction", true, fmt("motors H1 %+.0f H2 %+.0f, encoders H1 %+.0f H2 %+.0f", cal_.motor_pol[0], cal_.motor_pol[1],
                                                         cal_.enc_pol[0], cal_.enc_pol[1]));
            s.phase = 3;
            step_t0_ = t;
            last_pos_ = mean_mm();
            return false;
        }
        // back down to the rail bottom: drive down until the robot stops moving
        drive_out(-0.6);
        if (t - step_t0_ > 0.15) {
            const double m = mean_mm();
            if (std::abs(m - last_pos_) < 0.02 && t - step_t0_ > 0.4) { drive_out(0.0); rezero(0.0, 0.0); return true; }
            last_pos_ = m;
        }
        if (t - step_t0_ > 5.0) { raise("CAL-803", "could not return to the rail bottom"); return false; }
        return false;
    }
    case Step::CalHall: {
        if (first) { acc_[0] = acc_[1] = 0; acc_n_ = 0; step_t0_ = t; }
        if (t - step_t0_ < 0.1) return false;                  // let the robot settle
        for (int i = 0; i < 2; ++i) acc_[i] += hall_diff(i);
        if (++acc_n_ < 150) return false;                      // ~0.3 s average
        for (int i = 0; i < 2; ++i) cal_.hall_diff0_v[i] = acc_[i] / acc_n_;
        item("crossing sensor zero (49E)", hall_present(0) && hall_present(1),
             fmt("V_A - V_B at the centre: H1 %+.3f V, H2 %+.3f V", cal_.hall_diff0_v[0], cal_.hall_diff0_v[1]));
        return true;
    }
    case Step::CalServo: {
        // per leg: 0 = sweeping up from the low end until the 0-deg switch has been seen closed, 1 = on until it opens,
        // 3 = back down until it closes again (edge = 0 deg + window, met from outside like the 90-deg edge, so the
        // switch's hysteresis does not bias it), 2 = found. Then from 85 deg up until the 90-deg switch closes
        // (edge = 90 deg - window).
        const double upd = cfg_.servo_us_per_pod_deg, win = SWITCH_WINDOW_DEG * upd;
        const double nom0 = cfg_.servo_us_at_0;
        const char* name[2] = {"H1", "H2"};
        if (hal_.now_s() < swivel_ready_t_) return false;     // power-up hold (6 V rail settling) or a jam cool-down
        if (first) {
            s.phase = 0;
            for (int i = 0; i < 2; ++i) {
                sweep_us_[i] = std::max(cfg_.servo_us_min, nom0 - 200.0);
                sweep_state_[i] = 0;
                hal_.set_servo_us(L[i], sweep_us_[i]);
            }
            step_t0_ = t + 0.5;                                // let the pods reach the start
            return false;
        }
        if (t - step_t0_ < SERVO_DWELL_S) return false;
        step_t0_ = t;
        if (s.phase == 0) {
            bool all = true;
            for (int i = 0; i < 2; ++i) {
                const bool closed = hal_.swivel_switch(L[i], 0);
                if (sweep_state_[i] == 0 && closed) sweep_state_[i] = 1;
                if (sweep_state_[i] == 1 && !closed) sweep_state_[i] = 3;
                else if (sweep_state_[i] == 3 && closed) { sweep_state_[i] = 2; cal_.servo_us0[i] = sweep_us_[i] - win; }
                if (sweep_state_[i] == 2) continue;
                all = false;
                sweep_us_[i] += sweep_state_[i] == 3 ? -SERVO_STEP_US : SERVO_STEP_US;
                if (sweep_us_[i] > nom0 + 300.0) {
                    raise("CAL-802", std::string(name[i]) + (sweep_state_[i] == 0 ? " 0-deg switch never closed (horn more than a spline off, or switch / magnet missing)"
                                                                              : " 0-deg switch never opened again"));
                    return false;
                }
                hal_.set_servo_us(L[i], sweep_us_[i]);
            }
            if (!all) return false;
            for (int i = 0; i < 2; ++i) { sweep_us_[i] = cal_.servo_us0[i] + 85.0 * upd; sweep_state_[i] = 0; hal_.set_servo_us(L[i], sweep_us_[i]); }
            s.phase = 1;
            step_t0_ = t + 0.8;                                // let the pods swing over
            return false;
        }
        if (s.phase == 1) {
            bool all = true;
            for (int i = 0; i < 2; ++i) {
                if (sweep_state_[i] == 2) continue;
                if (hal_.swivel_switch(L[i], 1)) { sweep_state_[i] = 2; cal_.servo_us90[i] = sweep_us_[i] + win; continue; }
                all = false;
                sweep_us_[i] += SERVO_STEP_US;
                if (sweep_us_[i] > cal_.servo_us0[i] + 100.0 * upd) { raise("CAL-802", std::string(name[i]) + " 90-deg switch never closed"); return false; }
                hal_.set_servo_us(L[i], sweep_us_[i]);
            }
            if (!all) return false;
            for (int i = 0; i < 2; ++i) {
                if (cal_.servo_us0[i] < cfg_.servo_us_min || cal_.servo_us90[i] > cfg_.servo_us_max) {
                    raise("CAL-802", std::string(name[i]) + fmt(" needs %.0f .. %.0f us, the servo accepts %.0f .. %.0f: refit the horn one spline over",
                                                                cal_.servo_us0[i], cal_.servo_us90[i], cfg_.servo_us_min, cfg_.servo_us_max));
                    return false;
                }
                hal_.set_servo_us(L[i], cal_.servo_us0[i]);
            }
            servos_on_ = true;
            s.phase = 2;
            step_t0_ = t + 0.8;                                // back to 0 deg
            return false;
        }
        const bool ok = hal_.swivel_switch(H1, 0) && hal_.swivel_switch(H2, 0);
        item("servo end points (P09)", ok, fmt("H1 %.0f / %.0f us, H2 %.0f / %.0f us (0 / 90 deg)",
                                               cal_.servo_us0[0], cal_.servo_us90[0], cal_.servo_us0[1], cal_.servo_us90[1]));
        if (!ok) { raise("CAL-803", "a leg did not return to its 0-deg switch"); return false; }
        rezero(0.0, 0.0);
        return true;
    }
    case Step::CalTravelStart:
        for (int i = 0; i < 2; ++i) { cal_raw0_[i] = double(hal_.drive_encoder(L[i])); base_acc_[i] = 0; }
        base_n_ = 0;
        cal_travel_ = true;
        return true;
    case Step::CalScan: {
        // creep to 10 mm before bay 1's nominal centre, sweep slowly to 10 mm past it sampling both 49E pairs, then fit
        // a line per leg around the sample closest to the leg's zero (the response is linear for a few mm either side)
        const double cx = R.bay_x(1), half = 10.0;
        cal_travel_ = false;
        if (first) { scan_.clear(); s.phase = 0; scan_first_ = true; }
        if (s.phase == 0) {                                    // approach under position control
            speed_limit_ = 15.0;
            const bool done = drive_to(cx - half, scan_first_);
            speed_limit_ = 0;
            scan_first_ = false;
            if (done) { s.phase = 1; step_t0_ = t; last_pos_ = pos_along(); acc_[3] = t; }
            return false;
        }
        if (s.phase == 1) {                                    // creep at a fixed low duty (above the L298N dead zone)
            const double x = pos_along();
            scan_.push_back({x, hall_diff(0), hall_diff(1), hall_mean(0) - 2.5, hall_mean(1) - 2.5});
            if (std::abs(x - last_pos_) > 0.05) { last_pos_ = x; acc_[3] = t; }
            const bool end_stop = t - acc_[3] > 0.3;           // the last bay's centre is the rail end: stops there
            if (x < cx + half && !end_stop) {
                if (t - step_t0_ > 15.0) { raise("CAL-803", "crossing scan did not finish"); return false; }
                drive_out(0.25);
                return false;
            }
            drive_out(0.0);
            s.phase = 2;
            return false;
        }
        double xc = 0;
        for (int i = 0; i < 2; ++i) {
            // far from the magnet V_A - V_B also falls back to ~0 V: only look where the pair sees the field strongly
            // (pair mean above 2.5 V by at least 60 % of its peak), and there take the sample closest to the zero
            const double z0 = cal_.hall_diff0_v[i];
            double peak = 0;
            for (const auto& sm : scan_) peak = std::max(peak, i == 0 ? sm.m0 : sm.m1);
            double best = 1e9, xb = cx;
            for (const auto& sm : scan_) {
                if ((i == 0 ? sm.m0 : sm.m1) < 0.6 * peak) continue;
                const double e = std::abs((i == 0 ? sm.d0 : sm.d1) - z0);
                if (e < best) { best = e; xb = sm.x; }
            }
            double sx = 0, sy = 0, sxx = 0, sxy = 0;
            int n = 0;
            for (const auto& sm : scan_) {
                if (std::abs(sm.x - xb) > 2.0) continue;
                const double y = i == 0 ? sm.d0 : sm.d1;
                sx += sm.x; sy += y; sxx += sm.x * sm.x; sxy += sm.x * y; ++n;
            }
            const double den = n * sxx - sx * sx;
            const double slope = (n > 5 && std::abs(den) > 1e-9) ? (n * sxy - sx * sy) / den : 0.0;
            if (std::abs(slope) < 0.03) { raise("CAL-803", std::string(i == 0 ? "H1" : "H2") + " crossing sensor shows no slope across bay 1's centre"); return false; }
            const double icpt = (sy - slope * sx) / n;
            cal_.hall_slope_v_mm[i] = slope;
            xc += 0.5 * (z0 - icpt) / slope;
        }
        double x_far = -1e9;                                   // never aim past where the robot has been
        for (const auto& sm : scan_) x_far = std::max(x_far, sm.x);
        xc = std::min(xc, x_far);
        item("crossing sensor slope (49E)", true, fmt("H1 %+.3f V/mm, H2 %+.3f V/mm; bay 1 centre found %+.2f mm from the nominal estimate",
                                                       cal_.hall_slope_v_mm[0], cal_.hall_slope_v_mm[1], xc - cx));
        steps_.insert(steps_.begin() + 1, Step{Step::Drive, xc, "move to bay 1's true centre"});
        return true;
    }
    case Step::CalCounts: {
        cal_travel_ = false;
        for (int i = 0; i < 2; ++i) {
            const double counts = std::abs(double(hal_.drive_encoder(L[i])) - cal_raw0_[i]);
            cal_.counts_per_mm[i] = counts / R.bay_pitch;
            cal_.base_current_a[i] = base_n_ ? base_acc_[i] / base_n_ : 0.0;
        }
        const double nom = cfg_.drive.counts_per_mm();
        const bool ok = std::abs(cal_.counts_per_mm[0] / nom - 1) < 0.05 && std::abs(cal_.counts_per_mm[1] / nom - 1) < 0.05;
        item("encoder counts per mm", ok, fmt("H1 %.3f, H2 %.3f (nominal %.3f) over the %.2f mm bay pitch",
                                              cal_.counts_per_mm[0], cal_.counts_per_mm[1], nom, R.bay_pitch));
        item("motor no-load current", true, fmt("H1 %.2f A, H2 %.2f A while travelling", cal_.base_current_a[0], cal_.base_current_a[1]));
        if (!ok) { raise("CAL-803", "counts per mm more than 5 % off nominal (wrong pinion or encoder?)"); return false; }
        rezero(R.bay_x(1), 0.0);
        return true;
    }
    case Step::CalForkSpan: {
        const double spm = cfg_.fork.steps_per_mm();
        if (first) {
            hal_.fork_move_to_steps(hal_.fork_steps() + std::lround(R.fork_reach * 1.15 * spm), 40.0 * spm);
            reset_debounce(max_db_, hal_.fork_max_switch());
        }
        if (!debounced(max_db_, hal_.fork_max_switch())) {
            if (t - step_t0_ > 12.0) { raise("CAL-803", "fork reach switch never closed"); return false; }
            return false;
        }
        const long steps = hal_.fork_steps();
        hal_.fork_move_to_steps(steps, 0.0);
        // the home and reach switches each trip ~0.5 mm before their end and the 10 ms debounce carries the tines ~0.4 mm
        // on, so home-zero to reach-stop is close to the full reach (measured in the sim to within 0.05 %)
        cal_.fork_steps_per_mm = double(steps) / R.fork_reach;
        const bool ok = std::abs(cal_.fork_steps_per_mm / spm - 1) < 0.05;
        item("fork steps per mm", ok, fmt("%.2f steps/mm (nominal %.2f), %.0f steps home -> reach", cal_.fork_steps_per_mm, spm, double(steps)));
        if (!ok) { raise("CAL-803", "fork steps per mm more than 5 % off (lead screw or microstep setting?)"); return false; }
        return true;
    }
    case Step::CalTare:
    case Step::CalSpan: {
        if (first) { acc_[2] = 0; acc_n_ = 0; step_t0_ = t; }
        if (t - step_t0_ < 0.3) return false;
        acc_[2] += hal_.load_cell_raw_g();
        ++acc_n_;
        if (t - step_t0_ < 1.5) return false;                  // ~12 HX711 samples
        const double avg = acc_[2] / acc_n_;
        if (s.kind == Step::CalTare) {
            cal_.lc_tare_g = avg;
            item("load cell tare", std::abs(avg) < 2000.0, fmt("%.1f g raw with an empty fork", avg));
            return true;
        }
        cal_.lc_gain = cfg_.cal_ref_load_g / std::max(1.0, avg - cal_.lc_tare_g);
        const bool ok = cal_.lc_gain > 0.6 && cal_.lc_gain < 1.6;
        item("load cell span", ok, fmt("gain %.4f (%.1f g raw for the %.0f g reference)", cal_.lc_gain, avg - cal_.lc_tare_g, cfg_.cal_ref_load_g));
        if (!ok) { raise("CAL-803", "load-cell gain implausible (reference load missing or HX711 gain wrong?)"); return false; }
        carrying_ = true;
        return true;
    }
    case Step::CalFinish:
        carrying_ = false;
        cal_.valid = true;
        cal_.time_s = t;
        for (auto& d : dtcs_)
            if (d.code == "CAL-801") d.active = false;
        ++report_ver_;
        return true;
    default:
        return true;
    }
}

}  // namespace rl::control
