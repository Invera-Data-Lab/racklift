#include "control/controller.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace rl::control {

namespace {
std::string fmt(const char* f, double a = 0, double b = 0) {
    char buf[128];
    std::snprintf(buf, sizeof buf, f, a, b);
    return buf;
}
}  // namespace

Controller::Controller(Hal& hal, Config cfg) : hal_(hal), cfg_(std::move(cfg)) {
    crossing_deg_.assign(cfg_.rack.bays, 0.0);
    for (int b = 1; b < cfg_.rack.bays; ++b) crossing_deg_[b] = 90.0;   // the rack is set up this way (robot view too)
    enc_ref_ = encoder();
    last_t_ = hal_.now_s();
}

long Controller::encoder() const { return (hal_.drive_encoder(H1) + hal_.drive_encoder(H2)) / 2; }

bool Controller::debounced(Debounce& d, bool raw) {
    const double t = hal_.now_s();
    if (raw != d.last) { d.last = raw; d.since = t; }
    if (t - d.since >= cfg_.debounce_s) d.stable = raw;
    return d.stable;
}

bool Controller::on_crossing() {
    const bool a = debounced(hall_db_[0], hal_.crossing_hall(H1)), b = debounced(hall_db_[1], hal_.crossing_hall(H2));
    return a && b;
}

// ------------------------------------------------------------------ task queue
void Controller::home() { tasks_.push_back({Task::Home}); }
void Controller::go_to(int bay, int shelf) { tasks_.push_back({Task::GoTo, bay, shelf}); }
void Controller::pick(int bay, int shelf) { tasks_.push_back({Task::Pick, bay, shelf}); }
void Controller::place(int bay, int shelf) { tasks_.push_back({Task::Place, bay, shelf}); }
void Controller::run_demo_cycle(bool loop) { demo_loop_ = loop; tasks_.push_back({Task::Demo}); }

void Controller::stop() {
    tasks_.clear();
    steps_.clear();
    demo_loop_ = false;
    hal_.set_drive(0.0);
    duty_ = 0;
}

void Controller::clear_fault() { fault_.clear(); }

void Controller::fail(const std::string& why) {
    stop();
    fault_ = why;
}

// ------------------------------------------------------------------ planning
void Controller::plan_go_to(int bay, double z) {
    const auto& R = cfg_.rack;
    bay = std::clamp(bay, 0, R.bays - 1);
    int here = static_cast<int>(std::lround(x_ / R.bay_pitch));
    if (bay != here || axis_ == Axis::Horizontal) {
        if (axis_ == Axis::Vertical) {
            steps_.push_back({Step::Drive, 0.0, "descend to the crossings"});
            steps_.push_back({Step::Align, 0.0, "check parked on the crossings (Hall)"});
            if (bay != here) steps_.push_back({Step::Swivel, 90.0, "swivel legs to 90 deg"});
        }
        if (bay != here) {
            steps_.push_back({Step::Drive, R.bay_x(bay), fmt("travel to bay %.0f", bay)});
            steps_.push_back({Step::Align, 0.0, "check parked on the crossings (Hall)"});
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
        steps_.push_back({Step::Align, 0, "check parked on the crossings (Hall)"});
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
    }
    steps_.push_back({Step::Done, 0, "done"});
}

// ------------------------------------------------------------------ estimate
double Controller::pos_along() const {
    return axis_origin_ + (encoder() - enc_ref_) / cfg_.drive.counts_per_mm();
}

void Controller::update_estimate() {
    double p = pos_along();
    (axis_ == Axis::Vertical ? z_ : x_) = p;
}

// ------------------------------------------------------------------ drive loop (velocity profile + PI)
bool Controller::drive_to(double target, bool first) {
    const auto& D = cfg_.drive;
    const double t = hal_.now_s();
    const double dt = std::max(1e-4, t - last_t_);
    const double pos = pos_along();
    if (first) { v_int_ = 0; stall_t_ = 0; settle_t_ = 0; v_prof_ = 0; last_pos_ = pos; v_meas_ = 0; v_t0_ = t; }
    if (t - v_t0_ >= 0.01) {                                  // speed over >= 10 ms: encoder counts are coarse per tick
        v_meas_ = 0.5 * v_meas_ + 0.5 * (pos - last_pos_) / (t - v_t0_);
        last_pos_ = pos;
        v_t0_ = t;
    }
    last_t_ = t;

    const double err = target - pos;
    // trapezoid profile: accelerate, cruise, brake to stop exactly at the target
    double v_goal = std::copysign(std::min(D.max_speed, std::sqrt(2.0 * D.accel * std::abs(err))), err);
    v_prof_ += std::clamp(v_goal - v_prof_, -D.accel * dt, D.accel * dt);
    const double v_err = v_prof_ - v_meas_;
    v_int_ = std::clamp(v_int_ + v_err * dt, -25.0, 25.0);
    duty_ = std::clamp(v_prof_ / 110.0 + D.kp_vel * v_err + D.ki_vel * v_int_, -1.0, 1.0);

    if (std::abs(err) < D.pos_tol && std::abs(v_meas_) < 3.0) {
        settle_t_ += dt;
        if (settle_t_ > 0.08) { hal_.set_drive(0.0); duty_ = 0; return true; }
    } else {
        settle_t_ = 0;
    }
    const double mismatch = std::abs(hal_.drive_encoder(H1) - hal_.drive_encoder(H2)) / D.counts_per_mm();
    if (mismatch > D.encoder_mismatch_mm) {
        fail(fmt("drive encoders disagree by %.1f mm (H1 vs H2): pinion slip or a broken coupling", mismatch));
        return false;
    }
    stall_t_ = (std::abs(duty_) > 0.85 && std::abs(v_meas_) < 1.0) ? stall_t_ + dt : 0.0;
    if (stall_t_ > D.stall_time) {
        fail(fmt("drive stall at %.1f mm (motor cannot move the robot, duty %.2f)", pos, duty_));
        return false;
    }
    hal_.set_drive(duty_);
    return false;
}

// ------------------------------------------------------------------ steps
bool Controller::run_step(Step& s, bool first) {
    const auto& R = cfg_.rack;
    switch (s.kind) {
    case Step::Drive: {
        // the step's axis is the current one; plan_go_to orders steps so this always holds
        if (first) {
            last_t_ = hal_.now_s();
            if (axis_ == Axis::Vertical && (s.target < -0.5 || s.target > R.climb_max + 0.5)) { fail("climb target outside the rail"); return false; }
        }
        return drive_to(s.target, first);
    }
    case Step::Align: {
        if (first) step_t0_ = hal_.now_s();
        if (!on_crossing()) {                                 // give the debounce time to settle, then decide
            if (hal_.now_s() - step_t0_ < 3 * cfg_.debounce_s) return false;
            const bool a = hal_.crossing_hall(H1), b = hal_.crossing_hall(H2);
            fail(fmt(!a && !b ? "crossing Hall sensors (H1, H2) not seen at x %.1f z %.1f: not parked on the crossings"
                              : a ? "only H1's Hall sensor sees the crossing at x %.1f z %.1f (H2 not parked)"
                                  : "only H2's Hall sensor sees the crossing at x %.1f z %.1f (H1 not parked)", x_, z_));
            return false;
        }
        int b = static_cast<int>(std::lround(x_ / R.bay_pitch));
        x_ = R.bay_x(b); z_ = 0.0;                            // re-zero dead reckoning on the crossing
        enc_ref_ = encoder();
        axis_origin_ = axis_ == Axis::Vertical ? z_ : x_;
        return true;
    }
    case Step::Swivel: {
        if (first) {
            if (!on_crossing()) { fail("swivel refused: not parked on a crossing (deadbolt would block it)"); return false; }
            hal_.set_swivel_deg(s.target);
            step_t0_ = hal_.now_s();
        }
        if (hal_.now_s() - step_t0_ < cfg_.swivel.move_time(s.target - swivel_)) return false;
        swivel_ = s.target;
        int b = static_cast<int>(std::lround(x_ / R.bay_pitch));
        crossing_deg_[b] = swivel_;
        axis_ = swivel_ > 45.0 ? Axis::Horizontal : Axis::Vertical;
        enc_ref_ = encoder();
        axis_origin_ = axis_ == Axis::Vertical ? z_ : x_;
        return true;
    }
    case Step::Fork: {
        const auto& F = cfg_.fork;
        if (first) hal_.fork_move_to_steps(std::lround(s.target * F.steps_per_mm()), F.max_speed * F.steps_per_mm());
        fork_ = hal_.fork_steps() / F.steps_per_mm();
        const bool home = debounced(home_db_, hal_.fork_home_switch()), reach = debounced(max_db_, hal_.fork_max_switch());
        if (std::abs(fork_ - s.target) > 0.05) { step_t0_ = hal_.now_s(); return false; }
        if (hal_.now_s() - step_t0_ < 3 * cfg_.debounce_s) return false;      // let the end switch settle
        if (s.target >= R.fork_reach - 0.5 && !reach) { fail("fork reach switch not made at full reach (lost steps?)"); return false; }
        if (s.target <= 0.5 && !home) { fail("fork home switch not made when retracted (lost steps?)"); return false; }
        return true;
    }
    case Step::ForkHome: {
        const auto& F = cfg_.fork;
        if (first) hal_.fork_move_to_steps(hal_.fork_steps() - std::lround(R.fork_reach * 1.1 * F.steps_per_mm()), 40.0 * F.steps_per_mm());
        if (!debounced(home_db_, hal_.fork_home_switch())) return false;
        hal_.fork_move_to_steps(hal_.fork_steps(), 0.0);      // stop where the switch made
        hal_.fork_set_zero();
        fork_ = 0;
        return true;
    }
    case Step::Wait:
        if (first) step_t0_ = hal_.now_s();
        return hal_.now_s() - step_t0_ >= s.target;
    case Step::ExpectLoad: {
        if (first) { step_t0_ = hal_.now_s(); load_avg_ = hal_.load_cell_g(); }
        load_avg_ += 0.02 * (hal_.load_cell_g() - load_avg_);   // low-pass the noisy, 10 Hz HX711 reading
        if (hal_.now_s() - step_t0_ < 0.6) return false;      // let the reading settle
        bool load = load_avg_ > cfg_.load_present_g;
        if (load != (s.target > 0.5)) { fail(load ? "load cell: load still on board after place" : "load cell: no load after pick"); return false; }
        carrying_ = load;
        return true;
    }
    case Step::Done:
        ++tasks_done_;
        return true;
    }
    return true;
}

void Controller::step() {
    update_estimate();
    if (!fault_.empty()) { hal_.set_drive(0.0); return; }
    if (steps_.empty()) {
        if (tasks_.empty()) { task_label_.clear(); return; }
        Task t = tasks_.front();
        tasks_.pop_front();
        plan(t);
        step_started_ = false;
        if (steps_.empty()) return;
    }
    Step& s = steps_.front();
    const bool first = !step_started_;
    if (first) { step_started_ = true; step_t0_ = hal_.now_s(); }
    const double t_start = step_t0_;
    bool done = run_step(s, first);
    if (!fault_.empty()) return;
    if (!done && s.kind != Step::Swivel && s.kind != Step::Wait && hal_.now_s() - t_start > cfg_.step_timeout_s) {
        fail("timeout: " + s.label);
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
    st.crossing_deg = crossing_deg_;
    return st;
}

}  // namespace rl::control
