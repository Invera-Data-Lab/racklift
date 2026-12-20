#include "sim/sim_hal.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace rl::sim {

namespace {
constexpr double G = 9.81;
constexpr double LOAD_REST_DZ = -3.6;      // load mesh sits this far below the shelf's robot z (robot view)
std::string fmt(const char* f, double a = 0, double b = 0, double c = 0) {
    char buf[160];
    std::snprintf(buf, sizeof buf, f, a, b, c);
    return buf;
}
}  // namespace

SimHal::SimHal(const Rig& rig, const RobotParams& p, const control::Config& cfg) : rig_(rig), p_(p), cfg_(cfg) {
    const double r = rig.climb_pinion_r / 1000.0;
    v0_ = p.drive_rpm / 60.0 * 2.0 * M_PI * rig.climb_pinion_r;                       // mm/s
    stall_force_ = p.drive_count * p.drive_stall_nm * p.rack_eff / r;
    rated_force_ = p.drive_count * p.drive_rated_nm * p.rack_eff / r;
    // stepper: F_nut = 2 pi T eta / lead; the 1:2 stage halves it at the tines
    fork_force_limit_ = 2.0 * M_PI * p.stepper_nm * p.stepper_usable * p.screw_eff / (p.lead_mm / 1000.0) / p.stage_ratio;
    crossing_deg_.assign(rig.bays, 0.0);
    for (int b = 1; b < rig.bays; ++b) crossing_deg_[b] = 90.0;

    Physics::Setup s;
    s.robot_kg = rig.robot_kg - rig.fork_moving_kg;
    s.tines_kg = std::max(0.02, rig.fork_moving_kg);
    s.payload_kg = p.payload_kg;
    s.x_max_mm = rig.bay_pitch * (rig.bays - 1);
    s.z_max_mm = rig.climb_max;
    s.fork_reach_mm = rig.fork_reach;
    s.fork_force_n = fork_force_limit_;
    s.hold_force_n = p.self_locking ? 5000.0 : 0.0;
    s.load_x_mm = 0.0;
    s.load_y_mm = rig.fork_reach;
    s.load_z_mm = rig.shelves_z[0] + LOAD_REST_DZ;
    phys_ = std::make_unique<Physics>(s);
    m_.climb_force_hold_n = weight_n();
}

void SimHal::fault(const std::string& f) {
    if (f == last_fault_ || faults_.size() >= 50) return;       // report each distinct problem once
    last_fault_ = f;
    faults_.push_back(fmt("t=%.2fs ", t_) + f);
    std::fprintf(stderr, "[sim] %s\n", faults_.back().c_str());
}

double SimHal::weight_n() const {
    return (rig_.robot_kg + (phys_ && phys_->load_attached() ? p_.payload_kg : 0.0)) * G;
}

double SimHal::drive_available() const {
    // DC motor line: force falls from |d| x stall at standstill to 0 at d x no-load speed
    const double v = std::abs(phys_->robot_speed_mm_s());
    return std::max(0.0, stall_force_ * (std::abs(duty_) - v / v0_));
}

bool SimHal::parked_at(int bay) const {
    return std::abs(phys_->robot_x_mm() - rig_.bay_pitch * bay) <= p_.deadbolt_tol_mm && std::abs(phys_->robot_z_mm()) <= p_.deadbolt_tol_mm;
}
int SimHal::parked_bay() const {
    for (int b = 0; b < rig_.bays; ++b)
        if (parked_at(b)) return b;
    return -1;
}

long SimHal::drive_encoder() const { return std::lround(enc_); }

void SimHal::set_swivel_deg(double deg) {
    if (std::abs(deg - swivel_cmd_) < 1e-6) return;
    const int b = parked_bay();
    if (b < 0) {
        fault(fmt("swivel to %.0f deg blocked: not parked on a crossing (x %.1f, z %.1f): the deadbolt holds the turntable",
                  deg, phys_->robot_x_mm(), phys_->robot_z_mm()));
        return;
    }
    swivel_cmd_ = deg;
    swivel_bay_ = b;
    ++m_.swivels;
}

void SimHal::fork_move_to_steps(long steps, double max_steps_per_s) {
    fork_target_steps_ = static_cast<double>(steps);
    fork_rate_ = max_steps_per_s;
    if (max_steps_per_s <= 0) { fork_cmd_steps_ = fork_target_steps_; fork_rate_cur_ = 0; }
}
void SimHal::fork_set_zero() {
    fork_zero_ += fork_cmd_steps_;
    fork_target_steps_ -= fork_cmd_steps_;
    fork_cmd_steps_ = 0;
}
bool SimHal::fork_home_switch() const { return phys_->fork_mm() <= 0.5; }
bool SimHal::fork_max_switch() const { return phys_->fork_mm() >= rig_.fork_reach - 0.5; }
bool SimHal::crossing_hall() const {
    for (int b = 0; b < rig_.bays; ++b)
        if (std::abs(phys_->robot_x_mm() - rig_.bay_pitch * b) <= p_.hall_window_mm && std::abs(phys_->robot_z_mm()) <= p_.hall_window_mm)
            return true;
    return false;
}
double SimHal::load_cell_g() const {
    const double noise = 2.0 * std::sin(t_ * 37.0);
    return (phys_->load_attached() ? p_.payload_kg * 1000.0 : 0.0) + noise;
}

void SimHal::load_pose(double& x, double& y, double& z) const {
    if (phys_->load_attached()) {
        x = phys_->robot_x_mm(); y = phys_->fork_mm(); z = phys_->robot_z_mm() + carry_dz_;
    } else {
        x = rig_.bay_pitch * load_bay_; y = rig_.fork_reach; z = rig_.shelves_z[load_shelf_] + LOAD_REST_DZ;
    }
}

void SimHal::tick(double dt) {
    t_ += dt;
    const bool horiz = phys_->horizontal();
    const double along0 = horiz ? phys_->robot_x_mm() : phys_->robot_z_mm();

    // ---- swivel (servo slew through the gear); the drive is held while the pods turn
    const double pod_rate = 60.0 / (p_.servo_s_per_60 * p_.swivel_ratio);            // deg/s at the pod
    const bool swivelling = std::abs(swivel_cmd_ - swivel_) > 1e-6;
    if (swivelling) {
        swivel_ += std::clamp(swivel_cmd_ - swivel_, -pod_rate * dt, pod_rate * dt);
        if (swivel_bay_ >= 0) crossing_deg_[swivel_bay_] = swivel_;
        if (std::abs(swivel_cmd_ - swivel_) < 1e-6) {
            if (std::abs(swivel_ - 90.0) < 0.5) phys_->set_axis(true);
            else if (std::abs(swivel_) < 0.5) phys_->set_axis(false);
            else fault(fmt("legs stopped at %.0f deg: no rail in that direction", swivel_));
        }
    }

    // ---- drive: DC motor line + self-locking worm.
    // Needed force along the motion: weight + drag going up; going down a worm gear brakes gravity itself (it cannot
    // be back-driven), so only drag; horizontal: drag. Speed droops linearly with load (DC motor line); if |d| x stall
    // cannot supply the needed force the robot does not move (stall) and the worm holds it.
    if (swivelling || std::abs(duty_) < 1e-3) {
        if (p_.self_locking) phys_->drive_hold(); else phys_->drive_free();
    } else {
        const double f_lim = stall_force_ * std::abs(duty_);
        const double grav = horiz ? 0.0 : weight_n();
        const bool up = !horiz && duty_ > 0;
        const double need = p_.rolling_drag_n + (up ? grav : (!horiz && !p_.self_locking ? -grav : 0.0));
        const double frac = 1.0 - std::max(0.0, need) / f_lim;
        if (frac <= 0.0) {
            if (p_.self_locking) phys_->drive_hold(); else phys_->drive_velocity(0.0, f_lim);   // stalled
        } else {
            // the motor force limit has to cover gravity (up, or braking down through the worm) plus margin
            phys_->drive_velocity(duty_ * v0_ * frac, std::max(f_lim, grav * 1.5) + p_.rolling_drag_n);
        }
    }

    // ---- fork: open-loop step ramp. A stepper follows its steps exactly while its torque suffices: the tines get the
    // step rate as velocity plus a stiff position correction, through a motor limited to the stepper's force.
    // the driver ramps the step rate (trapezoid, like AccelStepper) at p_.fork_accel
    const double step_before = fork_cmd_steps_;
    const double spm = cfg_.fork.steps_per_mm(), acc = p_.fork_accel * spm;
    const double togo = fork_target_steps_ - fork_cmd_steps_;
    const double v_stop = std::sqrt(2.0 * acc * std::abs(togo));                       // fastest that still stops in time
    const double v_goal = std::copysign(std::min(fork_rate_, v_stop), togo);
    fork_rate_cur_ += std::clamp(v_goal - fork_rate_cur_, -acc * dt, acc * dt);
    if (std::abs(togo) < 1.0) { fork_rate_cur_ = 0; fork_cmd_steps_ = fork_target_steps_; }
    else fork_cmd_steps_ += std::clamp(fork_rate_cur_ * dt, -std::abs(togo), std::abs(togo));
    const double fork_cmd_mm = (fork_cmd_steps_ + fork_zero_) / cfg_.fork.steps_per_mm();
    const double fork_rate_mm_s = (fork_cmd_steps_ - step_before) / dt / cfg_.fork.steps_per_mm();
    phys_->fork_velocity(fork_rate_mm_s + 200.0 * (fork_cmd_mm - phys_->fork_mm()));

    phys_->step(dt);

    // ---- encoder, metrics
    const double along1 = phys_->horizontal() ? phys_->robot_x_mm() : phys_->robot_z_mm();
    const double moved = (phys_->horizontal() == horiz) ? along1 - along0 : 0.0;
    enc_ += moved * cfg_.drive.counts_per_mm();
    drive_force_ = phys_->drive_force_n();
    if (!phys_->horizontal()) {
        if (moved > 0) { m_.climb_force_max_n = std::max(m_.climb_force_max_n, drive_force_); up_dist_ += moved; up_time_ += dt; }
        if (moved < 0) { down_dist_ -= moved; down_time_ += dt; }
        m_.climb_force_hold_n = std::max(m_.climb_force_hold_n, weight_n());
    }
    if (std::abs(moved) > 0) m_.drive_energy_j += std::abs(drive_force_ * moved / 1000.0);
    m_.climb_speed_up_mm_s = up_time_ > 0 ? up_dist_ / up_time_ : 0;
    m_.climb_speed_down_mm_s = down_time_ > 0 ? down_dist_ / down_time_ : 0;
    const double fork_lag = std::abs(fork_cmd_mm - phys_->fork_mm());
    if (phys_->fork_mm() > 0.5 && phys_->fork_mm() < rig_.fork_reach - 0.5)              // free travel, not at an end stop
        m_.fork_force_max_n = std::max(m_.fork_force_max_n, std::abs(phys_->fork_force_n()));
    m_.fork_lag_max_mm = std::max(m_.fork_lag_max_mm, fork_lag);
    // lost steps: the stepper's force is used up (load too heavy / too fast) or the tines fell behind
    const bool at_stop = phys_->fork_mm() <= 0.5 || phys_->fork_mm() >= rig_.fork_reach - 0.5;
    fork_sat_t_ = (!at_stop && std::abs(phys_->fork_force_n()) >= 0.97 * fork_force_limit_) ? fork_sat_t_ + dt : 0.0;
    if (fork_sat_t_ > 0.02 || fork_lag > 3.0) {
        fault(fmt("fork lost steps: tines %.1f mm off the stepper (needs more than %.0f N)", fork_lag, fork_force_limit_));
        fork_zero_ += (phys_->fork_mm() - fork_cmd_mm) * cfg_.fork.steps_per_mm();   // the real driver now counts wrong
        fork_sat_t_ = 0;
    }

    // ---- rack mechanics: rail gaps at turned crossings, rail ends
    const double x = phys_->robot_x_mm(), z = phys_->robot_z_mm();
    for (int b = 0; b < rig_.bays; ++b) {
        const double bx = rig_.bay_pitch * b;
        if (!phys_->horizontal() && std::abs(x - bx) < 1.0 && z > 15.0 && std::abs(crossing_deg_[b]) > 0.5)
            fault(fmt("climbed off bay %.0f's crossing while it is turned to %.0f deg: rail gap", b, crossing_deg_[b]));
        if (phys_->horizontal() && std::abs(x - bx) < 60.0 && std::abs(x - bx) > p_.hall_window_mm && std::abs(crossing_deg_[b] - 90.0) > 0.5 && std::abs(moved) > 0)
            fault(fmt("driving into bay %.0f's crossing turned to %.0f deg: rail gap", b, crossing_deg_[b]));
    }
    if (!phys_->horizontal() && (z > rig_.climb_max + 0.2 || z < -0.6)) fault(fmt("hit the vertical rail end at z %.1f mm", z));

    // ---- load: pick when lifting with the tines under it, set down when lowering onto a shelf
    const bool tines_in = phys_->fork_mm() > rig_.fork_reach - 2.0;
    if (!phys_->load_attached()) {
        const double rest_z = rig_.shelves_z[load_shelf_];
        if (tines_in && std::abs(x - rig_.bay_pitch * load_bay_) < 2.0 && z > rest_z + 2.0 && z < rest_z + 25.0 && !phys_->horizontal()) {
            double lx, ly, lz;
            load_pose(lx, ly, lz);
            carry_dz_ = lz - z;
            phys_->attach_load();
            ++m_.picks;
            m_.max_load_carried_kg = std::max(m_.max_load_carried_kg, p_.payload_kg);
        }
    } else if (tines_in && !phys_->horizontal()) {
        for (int b = 0; b < rig_.bays; ++b) {
            for (size_t s = 0; s < rig_.shelves_z.size(); ++s) {
                const double sz = rig_.shelves_z[s];
                if (std::abs(x - rig_.bay_pitch * b) < 2.0 && z <= sz + 2.0 && z >= sz - 1.0 && moved < 0) {
                    load_bay_ = b;
                    load_shelf_ = static_cast<int>(s);
                    phys_->rest_load(rig_.bay_pitch * b, rig_.fork_reach, sz + LOAD_REST_DZ);
                    ++m_.places;
                }
            }
        }
    }
}

}  // namespace rl::sim
