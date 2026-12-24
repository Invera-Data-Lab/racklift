#include "control/controller.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace rl::control {

namespace {
std::string fmt(const char* f, double a = 0, double b = 0, double c = 0) {
    char buf[200];
    std::snprintf(buf, sizeof buf, f, a, b, c);
    return buf;
}
}  // namespace

Controller::Controller(Hal& hal, Config cfg) : hal_(hal), cfg_(std::move(cfg)) {
    crossing_deg_.assign(cfg_.rack.bays, 0.0);
    for (int b = 1; b < cfg_.rack.bays; ++b) crossing_deg_[b] = 90.0;   // the rack is set up this way (robot view too)
    for (int i = 0; i < 2; ++i) {                                      // nominal values until CALIBRATE runs
        cal_.counts_per_mm[i] = cfg_.drive.counts_per_mm();
        cal_.servo_us0[i] = cfg_.servo_us_at_0;
        cal_.servo_us90[i] = cfg_.servo_us_at_0 + 90.0 * cfg_.servo_us_per_pod_deg;
    }
    cal_.fork_steps_per_mm = cfg_.fork.steps_per_mm();
    ref_mm_ = mean_mm();
    drive_skew_ = leg_mm(0) - leg_mm(1);
    last_t_ = last_tick_ = hal_.now_s();
    for (int i = 0; i < 2; ++i) last_leg_mm_[i] = leg_mm(i);
    // power-up safe state (REV O6 findings): motors stopped, servos limp, stepper current capped, no swivel for the first
    // startup_hold_s while the 6 V rail settles
    hal_.set_drive(H1, 0.0);
    hal_.set_drive(H2, 0.0);
    release_servos();
    fork_run_a_ = std::min(cfg_.fork.run_current_a, ForkConfig::max_current_a);
    fork_hold_a_ = std::min(cfg_.fork.hold_current_a, ForkConfig::max_current_a);
    hal_.fork_set_current(fork_run_a_, fork_hold_a_);
    last_fork_steps_ = hal_.fork_steps();
    swivel_ready_t_ = hal_.now_s() + cfg_.startup_hold_s;
}

// ------------------------------------------------------------------ hardware with calibration applied
void Controller::drive_out(double duty) {
    duty_ = duty;
    hal_.set_drive(H1, duty * cal_.motor_pol[0]);
    hal_.set_drive(H2, duty * cal_.motor_pol[1]);
}
double Controller::leg_mm(int i) const {
    return cal_.enc_pol[i] * double(hal_.drive_encoder(i == 0 ? H1 : H2)) / cal_.counts_per_mm[i];
}
double Controller::mean_mm() const { return 0.5 * (leg_mm(0) + leg_mm(1)); }
void Controller::servo_to(double pod_deg) {
    for (int i = 0; i < 2; ++i)
        hal_.set_servo_us(i == 0 ? H1 : H2, cal_.servo_us0[i] + (cal_.servo_us90[i] - cal_.servo_us0[i]) * pod_deg / 90.0);
    servos_on_ = true;
}
void Controller::release_servos() {
    hal_.set_servo_us(H1, 0.0);
    hal_.set_servo_us(H2, 0.0);
    servos_on_ = false;
}
double Controller::hall_mean(int i) const {
    const Leg l = i == 0 ? H1 : H2;
    return 0.5 * (hal_.hall_v(l, 0) + hal_.hall_v(l, 1));
}
bool Controller::hall_present(int i) const { return hall_mean(i) > 2.5 + cfg_.hall_present_v; }
double Controller::hall_diff(int i) const {
    const Leg l = i == 0 ? H1 : H2;
    return hal_.hall_v(l, 0) - hal_.hall_v(l, 1);
}
double Controller::load_g() const { return (hal_.load_cell_raw_g() - cal_.lc_tare_g) * cal_.lc_gain; }

// REV O6 DRV8871 has no current-sense output and no physical motor NTC: when the HAL returns < 0,
// fall back seamlessly to the encoder-speed motor model and virtual thermal estimator.
double Controller::effective_motor_current_a(int i) const {
    const double hw = hal_.motor_current_a(i == 0 ? H1 : H2);
    if (hw >= 0.0) return hw;
    return ThermalEstimator::estimate_motor_current_a(duty_, hal_.supply_v(), v_meas_);
}

double Controller::effective_motor_temp_c(int i) const {
    const double hw = hal_.motor_temp_c(i == 0 ? H1 : H2);
    const double est = thermal_.motor_c(i);
    return hw >= 0.0 ? std::max(hw, est) : est;
}

void Controller::reset_debounce(Debounce& d, bool raw) { d = Debounce{raw, raw, hal_.now_s()}; }

bool Controller::debounced(Debounce& d, bool raw) {
    const double t = hal_.now_s();
    if (raw != d.last) { d.last = raw; d.since = t; }
    if (t - d.since >= cfg_.debounce_s) d.stable = raw;
    return d.stable;
}

// ------------------------------------------------------------------ DTCs, faults, health
FreezeFrame Controller::frame() const {
    FreezeFrame f;
    f.t = hal_.now_s(); f.x = x_; f.z = z_; f.swivel = swivel_; f.fork = fork_; f.duty = duty_;
    for (int i = 0; i < 2; ++i) {
        f.current[i] = effective_motor_current_a(i);
        f.temp[i] = effective_motor_temp_c(i);
    }
    f.supply_v = hal_.supply_v();
    f.task = task_label_;
    f.step = steps_.empty() ? "" : steps_.front().label;
    return f;
}

void Controller::raise(const char* code, const std::string& detail) {
    const DtcInfo* info = dtc_info(code);
    DtcRecord* rec = nullptr;
    for (auto& d : dtcs_)
        if (d.code == code && d.active) rec = &d;
    const double t = hal_.now_s();
    if (!rec) {
        dtcs_.push_back(DtcRecord{code, detail, true, 0, t, t, frame()});
        rec = &dtcs_.back();
    }
    ++rec->count;
    rec->last_t = t;
    rec->detail = detail;
    ++report_ver_;
    if (info && info->severity == Severity::Fault) fail(std::string(code) + ": " + info->text + " - " + detail);
}

void Controller::stop() {
    // stopped or failed while the servos turn: they may be jammed, so never leave them pushing
    if (!steps_.empty() && (steps_.front().kind == Step::Swivel || steps_.front().kind == Step::CalServo)) release_servos();
    tasks_.clear();
    steps_.clear();
    demo_loop_ = false;
    speed_limit_ = 0;
    cal_travel_ = false;
    drive_out(0.0);
}

void Controller::clear_fault() {
    fault_.clear();
    for (auto& d : dtcs_) d.active = false;                   // RESET: active codes become stored
    ++report_ver_;
}

void Controller::fail(const std::string& why) {
    stop();
    fault_ = why;
}

void Controller::update_battery(double dt) {
    const double v = hal_.supply_v();
    supply_avg_ = supply_avg_ <= 0 ? v : supply_avg_ + (v - supply_avg_) * std::clamp(dt / cfg_.battery_avg_s, 0.0, 1.0);
    if (!low_battery_ && supply_avg_ < cfg_.battery_low_v) {
        low_battery_ = true;
        low_parked_ = false;
        demo_loop_ = false;
        raise("PWR-602", fmt("%.1f V (low below %.1f V): finishing this job, then parking", supply_avg_, cfg_.battery_low_v));
    } else if (low_battery_ && supply_avg_ > cfg_.battery_ok_v) {
        low_battery_ = false;
        for (auto& d : dtcs_) if (d.code == "PWR-602") d.active = false;
        ++report_ver_;
    }
}

// on a low battery only: put down the load already on board, go home, look for faults
bool Controller::allowed_on_low_battery(const Task& t) const {
    return (t.kind == Task::Place && carrying_) || t.kind == Task::Home || t.kind == Task::SelfTest;
}

void Controller::update_health(double dt) {
    health_.run_s += dt;
    for (int i = 0; i < 2; ++i) {
        const double m = leg_mm(i);
        health_.travel_mm[i] += std::abs(m - last_leg_mm_[i]);
        last_leg_mm_[i] = m;
        health_.peak_current_a[i] = std::max(health_.peak_current_a[i], effective_motor_current_a(i));
        health_.max_temp_c[i] = std::max(health_.max_temp_c[i], effective_motor_temp_c(i));
    }
    const auto ts = thermal_.summary();
    if (ts.hottest_c > health_.max_board_temp_c) {
        health_.max_board_temp_c = ts.hottest_c;
        health_.hottest_part = ts.hottest_name;
    }
}

void Controller::update_thermal(double dt) {
    if (dt <= 0.0) return;
    BoardPowerInput in;
    in.vbat_v = hal_.supply_v();
    for (int i = 0; i < 2; ++i) in.motor_a[i] = effective_motor_current_a(i);
    const bool swivelling = !steps_.empty() && (steps_.front().kind == Step::Swivel || steps_.front().kind == Step::CalServo);
    const bool jammed = swivelling && swivel_phase_ == SwivelPhase::BackOff;
    for (int i = 0; i < 2; ++i) {
        in.servo_powered[i] = servos_on_;
        in.servo_moving[i] = servos_on_ && swivelling;
        in.servo_jammed[i] = servos_on_ && jammed;
    }
    const long fs = hal_.fork_steps();
    in.stepper_moving = (fs != last_fork_steps_);
    last_fork_steps_ = fs;
    in.stepper_run_a = fork_run_a_;
    in.stepper_hold_a = fork_hold_a_;
    thermal_.step(dt, in);

    const auto ts = thermal_.summary();
    if (ts.over_limit) {
        raise("BRD-611", std::string(ts.hottest_name) + fmt(" estimated at %.0f C (limit %.0f C)", ts.hottest_c, ts.hottest_limit_c));
    } else if (ts.over_warn && !board_warn_latched_) {
        board_warn_latched_ = true;
        raise("BRD-610", std::string(ts.hottest_name) + fmt(" estimated at %.0f C / %.0f C limit", ts.hottest_c, ts.hottest_limit_c));
    } else if (!ts.over_warn && ts.min_margin_c > 22.0) {
        board_warn_latched_ = false;
    }
}

void Controller::update_tmc_diag() {
    const TmcStatus st = hal_.tmc_status();
    if (!st.uart_ok) return;
    if (st.ot) {
        ++health_.tmc_ot_count;
        hal_.fork_move_to_steps(hal_.fork_steps(), 0.0);
        raise("FRK-411", fmt("TMC2209 thermal shutdown flag (level >= %.0f C)", double(st.ot_level_c ? st.ot_level_c : 143)));
        return;
    }
    if (st.otpw && !tmc_otpw_latched_) {
        tmc_otpw_latched_ = true;
        ++health_.tmc_otpw_count;
        raise("FRK-410", fmt("TMC2209 pre-warning flag (level >= %.0f C)", double(st.ot_level_c ? st.ot_level_c : 120)));
    } else if (!st.otpw) {
        tmc_otpw_latched_ = false;
    }
    const bool fork_moving = !steps_.empty() && (steps_.front().kind == Step::Fork || steps_.front().kind == Step::CalForkSpan);
    if (fork_moving && st.stallguard && !tmc_sg_latched_) {
        tmc_sg_latched_ = true;
        raise("FRK-412", fmt("TMC2209 StallGuard triggered (SG_RESULT = %.0f)", double(st.sg_result)));
    } else if (!st.stallguard) {
        tmc_sg_latched_ = false;
    }
}

std::string Controller::report_json(const std::string& source) const {
    return control::report_json(st_, cal_, dtcs_, health_, source);
}

// ------------------------------------------------------------------ task queue
void Controller::home() { tasks_.push_back({Task::Home}); }
void Controller::go_to(int bay, int shelf) { tasks_.push_back({Task::GoTo, bay, shelf}); }
void Controller::pick(int bay, int shelf) { tasks_.push_back({Task::Pick, bay, shelf}); }
void Controller::place(int bay, int shelf) { tasks_.push_back({Task::Place, bay, shelf}); }
void Controller::run_demo_cycle(bool loop) { demo_loop_ = loop; tasks_.push_back({Task::Demo}); }
void Controller::self_test() { tasks_.push_back({Task::SelfTest}); }
void Controller::calibrate() { tasks_.push_back({Task::Calibrate}); }

// ------------------------------------------------------------------ planning
void Controller::plan_go_to(int bay, double z) {
    const auto& R = cfg_.rack;
    bay = std::clamp(bay, 0, R.bays - 1);
    int here = static_cast<int>(std::lround(x_ / R.bay_pitch));
    if (bay != here || axis_ == Axis::Horizontal) {
        if (axis_ == Axis::Vertical) {
            steps_.push_back({Step::Drive, 0.0, "descend to the crossings"});
            steps_.push_back({Step::Centre, 0.0, "park on the crossings"});
            if (bay != here) steps_.push_back({Step::Swivel, 90.0, "swivel legs to 90 deg"});
        }
        if (bay != here) {
            steps_.push_back({Step::Drive, R.bay_x(bay), fmt("travel to bay %.0f", bay)});
            steps_.push_back({Step::Centre, 0.0, "centre on the crossings (49E)"});
        }
        steps_.push_back({Step::Swivel, 0.0, "swivel legs to 0 deg"});
    }
    if (std::abs(z - z_) > cfg_.drive.pos_tol || bay != here)
        steps_.push_back({Step::Drive, z, fmt(z >= z_ ? "climb to z %.0f mm" : "descend to z %.0f mm", z)});
}

void Controller::plan(const Task& t) {
    const auto& R = cfg_.rack;
    auto shelf_z = [&](int s) { return R.shelves_z[std::clamp(s, 0, int(R.shelves_z.size()) - 1)]; };
    switch (t.kind) {
    case Task::Home:
        task_label_ = "home";
        steps_.push_back({Step::ForkHome, 0, "home the forklift"});
        steps_.push_back({Step::Centre, 0, "park on the crossings"});
        break;
    case Task::GoTo:
        task_label_ = fmt("go to bay %.0f shelf %.0f", t.bay, t.shelf + 1);
        plan_go_to(t.bay, shelf_z(t.shelf));
        break;
    case Task::Pick: {
        task_label_ = fmt("pick bay %.0f shelf %.0f", t.bay, t.shelf + 1);
        double z = shelf_z(t.shelf);
        plan_go_to(t.bay, z);
        steps_.push_back({Step::Fork, R.fork_reach, "tines in under the load"});
        steps_.push_back({Step::Drive, z + R.pick_lift, "lift the load"});
        steps_.push_back({Step::Fork, 0.0, "retract with the load"});
        steps_.push_back({Step::ExpectLoad, 1, "load cell: load on board"});
        break;
    }
    case Task::Place: {
        task_label_ = fmt("place bay %.0f shelf %.0f", t.bay, t.shelf + 1);
        double z = shelf_z(t.shelf);
        plan_go_to(t.bay, z + R.pick_lift);
        steps_.push_back({Step::Fork, R.fork_reach, "tines out over the shelf"});
        steps_.push_back({Step::Drive, z, "set the load down"});
        steps_.push_back({Step::Fork, 0.0, "retract empty"});
        steps_.push_back({Step::ExpectLoad, 0, "load cell: empty"});
        break;
    }
    case Task::Demo:
        task_label_ = "demo cycle";
        tasks_.push_front({Task::Place, 0, 0});
        tasks_.push_front({Task::Pick, 1, 1});
        tasks_.push_front({Task::Place, 1, 1});
        tasks_.push_front({Task::Pick, 0, 0});
        if (demo_loop_) tasks_.push_back({Task::Demo});
        return;
    case Task::SelfTest:
        task_label_ = "self-test";
        steps_.push_back({Step::SelfTestRun, 0, "self-test"});
        break;
    case Task::Calibrate:
        task_label_ = "calibrate";
        plan_calibrate();
        break;
    }
    steps_.push_back({Step::Done, 0, "done"});
}

// ------------------------------------------------------------------ estimate
double Controller::pos_along() const { return axis_origin_ + (mean_mm() - ref_mm_); }

void Controller::update_estimate() {
    double p = pos_along();
    (axis_ == Axis::Vertical ? z_ : x_) = p;
}

void Controller::rezero(double x, double z) {
    x_ = x; z_ = z;
    ref_mm_ = mean_mm();
    drive_skew_ = leg_mm(0) - leg_mm(1);
    axis_origin_ = axis_ == Axis::Vertical ? z_ : x_;
}

// ------------------------------------------------------------------ drive loop (velocity profile + PI)
bool Controller::drive_to(double target, bool first) {
    const auto& D = cfg_.drive;
    const double t = hal_.now_s();
    const double dt = std::max(1e-4, t - last_t_);
    const double pos = pos_along();
    if (first) { v_int_ = 0; stall_t_ = 0; settle_t_ = 0; v_prof_ = 0; last_pos_ = pos; v_meas_ = 0; v_t0_ = t; wrong_dir_t_ = 0; }
    if (t - v_t0_ >= 0.01) {                                  // speed over >= 10 ms: encoder counts are coarse per tick
        v_meas_ = 0.5 * v_meas_ + 0.5 * (pos - last_pos_) / (t - v_t0_);
        last_pos_ = pos;
        v_t0_ = t;
    }
    last_t_ = t;

    const double vmax = speed_limit_ > 0 ? std::min(speed_limit_, D.max_speed) : D.max_speed;
    const double err = target - pos;
    double v_goal = std::copysign(std::min(vmax, std::sqrt(2.0 * D.accel * std::abs(err))), err);
    v_prof_ += std::clamp(v_goal - v_prof_, -D.accel * dt, D.accel * dt);
    const double v_err = v_prof_ - v_meas_;
    v_int_ = std::clamp(v_int_ + v_err * dt, -25.0, 25.0);
    const double duty = std::clamp(v_prof_ / 110.0 + D.kp_vel * v_err + D.ki_vel * v_int_, -1.0, 1.0);

    if (std::abs(err) < D.pos_tol && std::abs(v_meas_) < 3.0) {
        settle_t_ += dt;
        if (settle_t_ > 0.08) { drive_out(0.0); return true; }
    } else {
        settle_t_ = 0;
    }
    // H1 / H2 must move together: their difference may not drift from what it was at the last re-zero
    const double d0 = leg_mm(0), d1 = leg_mm(1);
    if (std::abs((d0 - d1) - drive_skew_) > D.encoder_mismatch_mm) {
        raise("DRV-102", fmt("H1 and H2 encoders %.1f mm apart (pinion slip or a broken coupling)", std::abs((d0 - d1) - drive_skew_)));
        return false;
    }
    wrong_dir_t_ = (std::abs(duty) > 0.5 && v_meas_ * duty < -5.0) ? wrong_dir_t_ + dt : 0.0;
    if (wrong_dir_t_ > 0.3) { raise("DRV-105", fmt("moving at %.0f mm/s against the drive command", v_meas_)); return false; }
    stall_t_ = (std::abs(duty) > 0.85 && std::abs(v_meas_) < 1.0) ? stall_t_ + dt : 0.0;
    if (stall_t_ > D.stall_time) { raise("DRV-101", fmt("stalled at %.1f mm, duty %.2f", pos, duty)); return false; }
    drive_out(duty);
    return false;
}

// ------------------------------------------------------------------ motion steps (calibration steps: calibration.cpp)
bool Controller::run_step(Step& s, bool first) {
    const auto& R = cfg_.rack;
    switch (s.kind) {
    case Step::Drive:
        if (first) {
            last_t_ = hal_.now_s();
            if (axis_ == Axis::Vertical && (s.target < -0.5 || s.target > R.climb_max + 0.5)) { raise("MOT-901", "climb target outside the rail"); return false; }
        }
        return drive_to(s.target, first);
    case Step::Centre: {
        if (first) step_t0_ = hal_.now_s();
        if (hal_.now_s() - step_t0_ < 3 * cfg_.debounce_s) return false;
        const bool a = hall_present(0), b = hall_present(1);
        if (!a || !b) {
            raise("HAL-301", fmt(!a && !b ? "neither leg sees the crossing at x %.1f z %.1f" : a ? "H2 does not see the crossing at x %.1f z %.1f"
                                                                                                  : "H1 does not see the crossing at x %.1f z %.1f", x_, z_));
            return false;
        }
        const int bay = static_cast<int>(std::lround(x_ / R.bay_pitch));
        if (axis_ == Axis::Vertical) { rezero(R.bay_x(bay), 0.0); return true; }    // the rail bottom is the centre
        // horizontal: creep onto the 49E zero (calibrated zero and slope per leg); err > 0 = past the centre in +x
        double err = 0;
        for (int i = 0; i < 2; ++i) err += 0.5 * (hall_diff(i) - cal_.hall_diff0_v[i]) / cal_.hall_slope_v_mm[i];
        if (std::abs(err) < cfg_.centre_tol_mm) {
            drive_out(0.0);
            if (hal_.now_s() - centre_ok_t_ > 0.08) { rezero(R.bay_x(bay), 0.0); return true; }
        } else {
            centre_ok_t_ = hal_.now_s();
            const double duty = std::clamp(-0.25 * err, -0.35, 0.35);
            drive_out(std::copysign(std::max(std::abs(duty), 0.2), duty));   // 0.2: above the L298N dead zone
        }
        return false;
    }
    case Step::Swivel: {
        const int pos = s.target > 45.0 ? 1 : 0;
        if (first) swivel_phase_ = SwivelPhase::Wait;
        if (swivel_phase_ == SwivelPhase::BackOff) {          // jammed: went back to the start angle, now let go
            if (hal_.now_s() - step_t0_ < cfg_.swivel.move_time(s.target - swivel_) + 0.25) return false;
            release_servos();
            swivel_ready_t_ = hal_.now_s() + cfg_.swivel.jam_cooldown_s;
            raise("SWV-201", jam_detail_);
            return false;
        }
        if (swivel_phase_ == SwivelPhase::Wait) {
            if (hal_.now_s() < swivel_ready_t_) return false;     // a jam just now: let the servos and their supply cool
            if (!hall_present(0) || !hall_present(1)) { raise("HAL-301", "swivel refused: not parked on the crossings"); return false; }
            servo_to(s.target);
            swivel_phase_ = SwivelPhase::Turn;
            step_t0_ = hal_.now_s();
            for (int i = 0; i < 2; ++i)                       // start the debouncers from the switches' present state
                for (int k = 0; k < 2; ++k) {
                    const bool raw = hal_.swivel_switch(i == 0 ? H1 : H2, k);
                    reset_debounce(sw_db_[i][k], raw);
                }
        }
        bool reached = true, both = false;
        for (int i = 0; i < 2; ++i) {
            const Leg l = i == 0 ? H1 : H2;
            const bool at = debounced(sw_db_[i][pos], hal_.swivel_switch(l, pos));
            const bool other = debounced(sw_db_[i][1 - pos], hal_.swivel_switch(l, 1 - pos));
            reached = reached && at;
            both = both || (at && other);
        }
        if (both) { raise("SWV-202", "a leg reports both 0 and 90 deg"); return false; }
        if (!reached) {
            if (hal_.now_s() - step_t0_ < 2.0 * cfg_.swivel.move_time(s.target - swivel_) + 0.5) return false;
            std::string legs;
            for (int i = 0; i < 2; ++i)
                if (!hal_.swivel_switch(i == 0 ? H1 : H2, pos)) legs += legs.empty() ? (i == 0 ? "H1" : "H2") : (i == 0 ? " H1" : " H2");
            jam_detail_ = legs + fmt(" did not reach %.0f deg; servos released, next swivel after %.0f s", s.target, cfg_.swivel.jam_cooldown_s);
            servo_to(swivel_);                                // one try to free it: back to where it came from
            swivel_phase_ = SwivelPhase::BackOff;
            step_t0_ = hal_.now_s();
            return false;
        }
        swivel_ = s.target;
        ++health_.swivels;
        int b = static_cast<int>(std::lround(x_ / R.bay_pitch));
        crossing_deg_[b] = swivel_;
        axis_ = swivel_ > 45.0 ? Axis::Horizontal : Axis::Vertical;
        rezero(x_, z_);
        return true;
    }
    case Step::Fork: {
        const double spm = cal_.fork_steps_per_mm;
        if (first) {
            hal_.fork_move_to_steps(std::lround(s.target * spm), cfg_.fork.max_speed * spm);
            reset_debounce(home_db_, hal_.fork_home_switch());
            reset_debounce(max_db_, hal_.fork_max_switch());
        }
        fork_ = hal_.fork_steps() / spm;
        const bool home = debounced(home_db_, hal_.fork_home_switch()), reach = debounced(max_db_, hal_.fork_max_switch());
        if (home && reach) { raise("FRK-401", "home and reach switches closed together"); return false; }
        if (std::abs(fork_ - s.target) > 0.05) { step_t0_ = hal_.now_s(); return false; }
        if (hal_.now_s() - step_t0_ < 3 * cfg_.debounce_s) return false;      // let the end switch settle
        if (s.target >= R.fork_reach - 0.5 && !reach) { raise("FRK-402", "reach switch not made at full reach"); return false; }
        if (s.target <= 0.5 && !home) { raise("FRK-402", "home switch not made when retracted"); return false; }
        if (s.target >= R.fork_reach - 0.5) ++health_.fork_cycles;
        return true;
    }
    case Step::ForkHome: {
        const double spm = cal_.fork_steps_per_mm;
        if (first) {
            hal_.fork_move_to_steps(hal_.fork_steps() - std::lround(R.fork_reach * 1.1 * spm), 40.0 * spm);
            reset_debounce(home_db_, hal_.fork_home_switch());
        }
        if (!debounced(home_db_, hal_.fork_home_switch())) return false;
        hal_.fork_move_to_steps(hal_.fork_steps(), 0.0);      // stop where the switch made
        hal_.fork_set_zero();
        fork_ = 0;
        return true;
    }
    case Step::Wait:
        if (first) step_t0_ = hal_.now_s();
        return hal_.now_s() - step_t0_ >= s.target;
    case Step::Cool: {                                         // motors or board too hot: wait until cooled with hysteresis
        drive_out(0.0);
        const bool motors_ok = std::max(effective_motor_temp_c(0), effective_motor_temp_c(1)) < cfg_.cool_c;
        const bool board_ok = thermal_.summary().min_margin_c > 25.0;
        return motors_ok && board_ok;
    }
    case Step::ExpectLoad: {
        if (first) { step_t0_ = hal_.now_s(); load_avg_ = load_g(); }
        load_avg_ += 0.02 * (load_g() - load_avg_);            // low-pass the noisy, 10 Hz HX711 reading
        if (hal_.now_s() - step_t0_ < 0.6) return false;
        const bool load = load_avg_ > cfg_.load_present_g;
        if (load != (s.target > 0.5)) { raise("LDC-702", load ? fmt("%.0f g still on board after place", load_avg_) : fmt("%.0f g after pick", load_avg_)); return false; }
        carrying_ = load;
        if (load) ++health_.picks; else ++health_.places;
        return true;
    }
    case Step::Done:
        ++tasks_done_;
        ++health_.tasks;
        return true;
    default:
        return run_cal_step(s, first);
    }
}

void Controller::step() {
    const double t = hal_.now_s();
    const double dt = t - last_tick_;
    update_thermal(dt);
    update_health(dt);
    update_battery(dt);
    update_tmc_diag();
    last_tick_ = t;
    update_estimate();
    if (!fault_.empty()) { drive_out(0.0); return; }
    if (steps_.empty()) {
        while (low_battery_ && !tasks_.empty() && !allowed_on_low_battery(tasks_.front())) {
            tasks_.pop_front();
            raise("PWR-602", fmt("%.1f V: job refused", supply_avg_));
        }
        if (tasks_.empty() && low_battery_ && !low_parked_) {     // down on the crossings, fork in: safe when the power goes
            low_parked_ = true;
            task_label_ = "low battery";
            steps_.push_back({Step::ForkHome, 0, "home the forklift"});
            if (axis_ == Axis::Vertical) steps_.push_back({Step::Drive, 0.0, "descend to the crossings"});
            steps_.push_back({Step::Centre, 0, "park on the crossings"});
            step_started_ = false;
        } else {
            if (tasks_.empty()) { task_label_.clear(); return; }
            Task tk = tasks_.front();
            tasks_.pop_front();
            if (low_battery_) low_parked_ = false;
            plan(tk);
        }
        step_started_ = false;
        if (steps_.empty()) return;
    }
    // thermal budget: before any drive or swivel step, let hot motors or hot REV O6 board parts cool down
    if (!step_started_ && (steps_.front().kind == Step::Drive || steps_.front().kind == Step::Swivel)) {
        const double mhot = std::max(effective_motor_temp_c(0), effective_motor_temp_c(1));
        const auto ts = thermal_.summary();
        if (steps_.front().kind == Step::Drive && mhot > cfg_.hot_c) {
            raise("DRV-140", fmt("motor at %.0f C, pausing until below %.0f C", mhot, cfg_.cool_c));
            steps_.push_front({Step::Cool, 0, "motors cooling down"});
        } else if (ts.over_warn) {
            raise("BRD-610", std::string(ts.hottest_name) + fmt(" at %.0f C / %.0f C, pausing to cool", ts.hottest_c, ts.hottest_limit_c));
            steps_.push_front({Step::Cool, 0, "board cooling down"});
        }
    }
    Step& s = steps_.front();
    const bool first = !step_started_;
    if (first) { step_started_ = true; step_t0_ = hal_.now_s(); s.phase = 0; }
    const double t_start = step_t0_;
    const Step::Kind kind = s.kind;
    const std::string label = s.label;
    bool done = run_step(s, first);                           // may insert steps: `s` is not valid after this
    if (cal_travel_ && std::abs(duty_) > 0.3) {               // CALIBRATE: no-load current while travelling
        for (int i = 0; i < 2; ++i) base_acc_[i] += effective_motor_current_a(i);
        ++base_n_;
    }
    if (!fault_.empty()) return;
    const bool long_step = kind == Step::Swivel || kind == Step::Wait || kind == Step::Cool || kind >= Step::SelfTestRun;
    if (!done && !long_step && hal_.now_s() - t_start > cfg_.step_timeout_s) {
        raise("MOT-901", "timeout: " + label);
        return;
    }
    if (done) { steps_.pop_front(); step_started_ = false; update_estimate(); }
}

Status Controller::status() const {
    Status st;
    st.mode = !fault_.empty() ? "fault" : idle() ? "idle" : "running";
    st.task = task_label_;
    st.step = steps_.empty() ? "" : steps_.front().label;
    st.fault = fault_;
    st.x = x_; st.z = z_;
    st.swivel_deg = swivel_;
    st.fork_mm = fork_;
    st.drive_duty = duty_;
    st.bay = static_cast<int>(std::lround(x_ / cfg_.rack.bay_pitch));
    for (size_t i = 0; i < cfg_.rack.shelves_z.size(); ++i)
        if (std::abs(z_ - cfg_.rack.shelves_z[i]) < 1.0) st.shelf = static_cast<int>(i);
    st.carrying = carrying_;
    st.tasks_done = tasks_done_;
    st.load_g = load_avg_;
    st.crossing_deg = crossing_deg_;
    return st;
}

}  // namespace rl::control
