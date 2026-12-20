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

SimHal::SimHal(const Rig& rig, const RobotParams& p, const control::Config& cfg, Fidelity f)
    : rig_(rig), p_(p), cfg_(cfg), fid_(f) {
    const double r = rig.climb_pinion_r / 1000.0;
    v0_ = p.drive_rpm / 60.0 * 2.0 * M_PI * rig.climb_pinion_r;                       // mm/s
    stall_force_ = p.drive_count * p.drive_stall_nm * p.rack_eff / r;
    rated_force_ = p.drive_count * p.drive_rated_nm * p.rack_eff / r;
    // stepper: F_nut = 2 pi T eta / lead; the 1:2 stage halves it at the tines
    fork_force_limit_ = 2.0 * M_PI * p.stepper_nm * p.stepper_usable * p.screw_eff / (p.lead_mm / 1000.0) / p.stage_ratio;
    // devices: output-referred motor constant from the no-load speed, winding resistance from the stall torque
    const double w0 = p.drive_rpm / 60.0 * 2.0 * M_PI;
    for (int i = 0; i < 2; ++i) {
        WormMotor& m = mot_[i];
        m.k = 12.0 / w0;
        m.eff = p.worm_eff;
        m.r_ohm = m.k * 12.0 * m.eff / p.drive_stall_nm;
        m.ratio = p.motor_ratio;
        m.ppr = p.encoder_ppr;
        m.drv_v0 = p.drv_v0;
        m.drv_ohm = p.drv_ohm;
        srv_[i].speed_dps = 60.0 / (p.servo_s_per_60 * p.swivel_ratio);
        srv_[i].deadband_deg = p.servo_deadband;
        hall_[i].on_mm = p.hall_on;
        hall_[i].off_mm = p.hall_off;
    }
    mot_[1].k_tol = p.h2_k; mot_[1].r_tol = p.h2_r; mot_[1].pitch_tol = p.h2_pitch; srv_[1].speed_tol = p.h2_servo;
    hall_[0].offset_mm = p.h1_hall_off; hall_[1].offset_mm = p.h2_hall_off;
    for (LimitSwitch* w : {&sw_home_, &sw_max_}) { w->trip_mm = p.sw_trip; w->hyst_mm = p.sw_hyst; w->bounce_s = p.sw_bounce_s; }
    lc_.rate_hz = p.lc_rate; lc_.noise_g = p.lc_noise; lc_.counts_per_g = p.lc_counts_per_g;
    // rotor inertia reflected through the gearbox acts as extra mass at the pinion (per motor)
    m_eff_kg_ = 2.0 * p.rotor_j * p.motor_ratio * p.motor_ratio / std::pow(rig.climb_pinion_r / 1000.0, 2);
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
    stp_.hold_force_n = fork_force_limit_;
    stp_.rps_half = p.stepper_half_rps;
    stp_.steps_per_rev = p.steps_per_rev * p.microsteps;
    fork_force_now_ = fork_force_limit_;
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


long SimHal::drive_encoder(control::Leg leg) const {
    return fid_ == Fidelity::Ideal ? std::lround(enc_) : mot_[leg].read();
}

void SimHal::set_swivel_deg(double deg) {
    if (std::abs(deg - srv_[0].cmd) < 1e-6) return;
    const int b = parked_bay();
    if (b < 0) {
        fault(fmt("swivel to %.0f deg blocked: not parked on a crossing (x %.1f, z %.1f): the deadbolt holds the turntable",
                  deg, phys_->robot_x_mm(), phys_->robot_z_mm()));
        return;
    }
    srv_[0].cmd = srv_[1].cmd = deg;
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

void SimHal::load_pose(double& x, double& y, double& z) const {
    if (phys_->load_attached()) {
        x = phys_->robot_x_mm(); y = phys_->fork_mm(); z = phys_->robot_z_mm() + carry_dz_;
    } else {
        x = rig_.bay_pitch * load_bay_; y = rig_.fork_reach; z = rig_.shelves_z[load_shelf_] + LOAD_REST_DZ;
    }
}

// IDEAL: both motors as one DC force line; the worm self-locks (see drive_realistic for the per-motor model)
void SimHal::drive_ideal(bool swivelling, bool horiz) {
    for (WormMotor& m : mot_) { m.current = 0; m.torque = 0; }
    if (swivelling || std::abs(duty_) < 1e-3) {
        if (p_.self_locking) phys_->drive_hold(); else phys_->drive_free();
        return;
    }
    const double f_lim = stall_force_ * std::abs(duty_);
    const double grav = horiz ? 0.0 : weight_n();
    const bool up = !horiz && duty_ > 0;
    const double need = p_.rolling_drag_n + (up ? grav : (!horiz && !p_.self_locking ? -grav : 0.0));
    const double frac = 1.0 - std::max(0.0, need) / f_lim;
    if (frac <= 0.0) {
        if (p_.self_locking) phys_->drive_hold(); else phys_->drive_velocity(0.0, f_lim);
    } else {
        phys_->drive_velocity(duty_ * v0_ * frac, std::max(f_lim, grav * 1.5) + p_.rolling_drag_n);
    }
}

// REALISTIC: each worm-gear motor on its own behind its L298N channel. Current = (PWM voltage - bridge loss - back-EMF) / R, torque = k i eta (each unit
// with its own k / R spread, so H1 and H2 share the load unevenly). The robot settles at the speed where the summed
// pinion force meets the load (weight going up, drag); a self-locking worm cannot be back-driven, so gravity never
// helps it down and a motor that cannot lift simply stalls. The rotor inertia, reflected through the gearbox, makes
// the speed follow with the drive's mechanical time constant.
void SimHal::drive_realistic(bool swivelling, bool horiz, double dt) {
    const double r = rig_.climb_pinion_r / 1000.0;                               // m
    const double v = phys_->robot_speed_mm_s() / 1000.0;                         // m/s along the rail
    for (WormMotor& m : mot_) m.drive(duty_, v / r);                             // currents at the actual speed
    if (swivelling || std::abs(duty_) < 1e-3) {
        v_cmd_ = 0;
        if (p_.self_locking) phys_->drive_hold(); else phys_->drive_free();
        return;
    }
    // summed force line F(v) = A - B v  (along the duty's direction)
    // the L298N's loss (v0 + rd x I) sits in series with each motor: less force, slower, a dead zone at low duty
    double A = 0, B = 0;
    for (const WormMotor& m : mot_) {
        const double kk = m.k * m.k_tol, rr = m.r_ohm * m.r_tol + m.drv_ohm;
        A += kk * m.eff * std::max(0.0, std::abs(duty_) * m.v_supply - m.drv_v0) / rr * p_.rack_eff / r;
        B += kk * kk * m.eff / rr * p_.rack_eff / (r * r);
    }
    const double load = p_.rolling_drag_n + ((!horiz && duty_ > 0) ? weight_n() : 0.0);
    const double v_ss = A > load ? (A - load) / B : 0.0;                         // m/s
    if (v_ss <= 0.0 && p_.self_locking) { v_cmd_ = 0; phys_->drive_hold(); return; }   // stalled: the worm holds
    const double mass = rig_.robot_kg + (carrying() ? p_.payload_kg : 0.0) + m_eff_kg_;
    const double tau = mass / B;                                                 // mechanical time constant
    const double target = std::copysign(v_ss, duty_);
    v_cmd_ += (target - v_cmd_) * std::min(1.0, dt / std::max(tau, 1e-4));
    phys_->drive_velocity(v_cmd_ * 1000.0, std::max(A, weight_n() * 1.5) + p_.rolling_drag_n);
}

void SimHal::tick(double dt) {
    t_ += dt;
    const bool horiz = phys_->horizontal();
    const double along0 = horiz ? phys_->robot_x_mm() : phys_->robot_z_mm();

    // ---- swivel: one servo per leg through its 1:2 gear; the drive is held while the pods turn
    const bool swivelling = srv_[0].moving() || srv_[1].moving();
    if (swivelling) {
        const double load = p_.pod_drag_nm / (p_.servo_nm * p_.swivel_ratio);
        for (Servo& v : srv_) v.step(dt, fid_, load);
        if (swivel_bay_ >= 0) crossing_deg_[swivel_bay_] = swivel();
        if (!srv_[0].moving() && !srv_[1].moving()) {
            if (std::abs(swivel() - 90.0) < 0.5) phys_->set_axis(true);
            else if (std::abs(swivel()) < 0.5) phys_->set_axis(false);
            else fault(fmt("legs stopped at %.0f deg: no rail in that direction", swivel()));
        }
    }

    // ---- drive
    if (fid_ == Fidelity::Ideal) drive_ideal(swivelling, horiz);
    else drive_realistic(swivelling, horiz, dt);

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
    fork_force_now_ = stp_.force_at(fork_rate_cur_, fid_);                       // pull-out curve in REALISTIC
    phys_->fork_force_limit(fork_force_now_);
    phys_->fork_velocity(fork_rate_mm_s + 200.0 * (fork_cmd_mm - phys_->fork_mm()));

    phys_->step(dt);

    // ---- encoder, metrics
    const double along1 = phys_->horizontal() ? phys_->robot_x_mm() : phys_->robot_z_mm();
    const double moved = (phys_->horizontal() == horiz) ? along1 - along0 : 0.0;
    enc_ += moved * cfg_.drive.counts_per_mm();
    for (WormMotor& m : mot_) m.encode(moved, rig_.climb_pinion_r);
    m_.encoder_mismatch_max_mm = std::max(m_.encoder_mismatch_max_mm, std::abs(mot_[0].counts - mot_[1].counts) / mot_[0].counts_per_mm(rig_.climb_pinion_r));
    for (int i = 0; i < 2; ++i) {
        m_.motor_current_max_a[i] = std::max(m_.motor_current_max_a[i], std::abs(mot_[i].current));
        m_.driver_w_max[i] = std::max(m_.driver_w_max[i], mot_[i].driver_w);
        if (!phys_->horizontal() && moved > 0) m_.v_terminal_min = std::min(m_.v_terminal_min, std::abs(mot_[i].v_terminal));
    }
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
    fork_sat_t_ = (!at_stop && std::abs(phys_->fork_force_n()) >= 0.97 * fork_force_now_) ? fork_sat_t_ + dt : 0.0;
    if (fork_sat_t_ > 0.02 || fork_lag > 3.0) {
        fault(fmt("fork lost steps: tines %.1f mm off the stepper (needs more than %.0f N at this speed)", fork_lag, fork_force_now_));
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

    // ---- sensors: per-leg Hall sensors, fork end switches, load cell
    int near = 0;
    for (int b = 1; b < rig_.bays; ++b) if (std::abs(x - rig_.bay_pitch * b) < std::abs(x - rig_.bay_pitch * near)) near = b;
    for (HallSensor& h : hall_) h.update(x - rig_.bay_pitch * near, z, fid_);
    sw_home_.update(t_, phys_->fork_mm(), fid_, rng_);
    sw_max_.update(t_, rig_.fork_reach - phys_->fork_mm(), fid_, rng_);
    lc_.update(t_, phys_->load_attached() ? p_.payload_kg * 1000.0 : 0.0, fid_, rng_);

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
