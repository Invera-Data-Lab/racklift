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

// ------------------------------------------------------------------ assembly
Assembly Assembly::random(uint64_t seed, const RobotParams& p, int bays) {
    Rng r;
    r.s ^= seed * 0x2545F4914F6CDD1Dull + 1;
    for (int i = 0; i < 4; ++i) r.uniform();
    auto sym = [&](double a) { return (2.0 * r.uniform() - 1.0) * a; };
    Assembly a;
    for (int i = 0; i < 2; ++i) {
        a.motor_pol[i] = r.uniform() < p.spread_reversed ? -1 : 1;
        a.enc_pol[i] = r.uniform() < p.spread_reversed ? -1 : 1;
        a.horn_deg[i] = sym(p.spread_horn_deg);
        a.hall_mm[i] = sym(p.spread_hall_mm);
        for (int ic = 0; ic < 2; ++ic) a.hall_zero_v[i][ic] = sym(p.spread_hall_zero_v);
        a.pinion_scale[i] = 1.0 + sym(p.spread_pinion);
    }
    a.fork_scale = 1.0 + sym(p.spread_fork);
    a.lc_offset_g = sym(p.spread_lc_offset_g);
    a.lc_gain = 1.0 + sym(p.spread_lc_gain);
    a.magnet_mm.resize(2 * bays);
    for (double& m : a.magnet_mm) m = sym(p.spread_magnet_mm);
    return a;
}

std::string Assembly::describe() const {
    std::string s;
    for (int i = 0; i < 2; ++i) {
        s += fmt(i == 0 ? "H1  motor %+.0f  encoder %+.0f  horn %+.1f deg" : "H2  motor %+.0f  encoder %+.0f  horn %+.1f deg", motor_pol[i], enc_pol[i], horn_deg[i]);
        s += fmt("  P08 %+.2f mm  pinion %+.2f %%", hall_mm[i], (pinion_scale[i] - 1) * 100) + "\n";
    }
    s += fmt("fork %+.2f %%  load cell offset %+.0f g  gain %+.1f %%", (fork_scale - 1) * 100, lc_offset_g, (lc_gain - 1) * 100) + "\n";
    return s;
}

// ------------------------------------------------------------------ SimHal
SimHal::SimHal(const Rig& rig, const RobotParams& p, const control::Config& cfg, Fidelity f, Assembly as)
    : rig_(rig), p_(p), cfg_(cfg), fid_(f), as_(std::move(as)) {
    if (as_.magnet_mm.size() < size_t(2 * rig.bays)) as_.magnet_mm.resize(2 * rig.bays, 0.0);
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
        m.drv_v0 = p.power.on ? p.power.drv_v0 : p.drv_v0;
        m.drv_ohm = p.power.on ? p.power.drv_ohm + p.power.motor_path_ohm : p.drv_ohm;
        srv_[i].speed_dps = 60.0 / (p.servo_s_per_60 * p.swivel_ratio);
        srv_[i].deadband_deg = p.servo_deadband;
        LinearHall& h = hall_[i];
        h.peak_v = p.hall_peak_v; h.sigma_mm = p.hall_sigma_mm; h.spacing_mm = p.hall_spacing_mm; h.noise_v = p.hall_noise_v;
        for (int ic = 0; ic < 2; ++ic) h.zero_v[ic] = as_.hall_zero_v[i][ic];
        for (int k = 0; k < 2; ++k) {
            HallSwitch& w = sw_pod_[i][k];
            w.at_deg = k ? 90.0 : 0.0; w.window_deg = p.switch_window_deg; w.hyst_deg = p.switch_hyst_deg;
        }
        heat_[i].rth_k_w = p.motor_rth; heat_[i].cth_j_k = p.motor_cth; heat_[i].ambient_c = heat_[i].temp_c = p.ambient_c;
        mot_[i].pitch_tol = as_.pinion_scale[i];
    }
    mot_[1].k_tol = p.h2_k; mot_[1].r_tol = p.h2_r; mot_[1].pitch_tol *= p.h2_pitch; srv_[1].speed_tol = p.h2_servo;
    fork_spm_ = cfg.fork.steps_per_mm() * as_.fork_scale;
    supply_v_ = p.supply_v;
    if (p.power.on) { pow_.init(p.power); supply_v_ = pow_.vbat(); }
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
    update_sensors();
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
    return std::max(0.0, stall_force_ * (std::abs(duty()) - v / v0_));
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
    const double c = fid_ == Fidelity::Ideal ? enc_[leg] : mot_[leg].counts;
    return as_.enc_pol[leg] * static_cast<long>(std::floor(c));
}

// servo: pulse width -> pod angle through the 1:2 gear, plus the horn's fitting error; 0 us = no pulses = limp
void SimHal::set_servo_us(control::Leg leg, double us) {
    servo_us_[leg] = us;
    if (us > 0) servo_target_[leg] = (us - p_.servo_us0) / p_.servo_us_per_deg + as_.horn_deg[leg];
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

control::TmcStatus SimHal::tmc_status() const {
    control::TmcStatus s;
    s.uart_ok = node_ok_[2];
    if (!s.uart_ok) return s;
    s.otpw = tmc_.otpw;
    s.ot = tmc_.ot;
    s.stallguard = tmc_.stallguard;
    s.ot_level_c = tmc_.ot_level_c;
    s.sg_result = tmc_.sg_result;
    return s;
}

void SimHal::load_pose(double& x, double& y, double& z) const {
    if (phys_->load_attached()) {
        x = phys_->robot_x_mm(); y = phys_->fork_mm(); z = phys_->robot_z_mm() + carry_dz_;
    } else {
        x = rig_.bay_pitch * load_bay_; y = rig_.fork_reach; z = rig_.shelves_z[load_shelf_] + LOAD_REST_DZ;
    }
}

// pods: each servo drives its pod towards the pulse's angle, between the hard stops; the Center-Presence deadbolt
// lets a pod (and the crossing turntable it carries) turn only while the robot is parked on that bay's crossings
void SimHal::update_servos(double dt) {
    const int b = parked_bay();
    const double load = p_.pod_drag_nm / (p_.servo_nm * p_.swivel_ratio);
    bool moved = false;
    for (int i = 0; i < 2; ++i) {
        Servo& v = srv_[i];
        jammed_[i] = false;
        if (servo_us_[i] <= 0) { v.cmd = v.angle; continue; }               // limp: stays where it is
        const double goal = std::clamp(servo_target_[i], -0.5, 90.5);         // hard stops
        if (b < 0) {
            if (std::abs(goal - v.angle) > 2.0)
                fault(fmt("swivel to %.0f deg blocked: not parked on a crossing (x %.1f, z %.1f): the deadbolt holds the turntable",
                          goal, phys_->robot_x_mm(), phys_->robot_z_mm()));
            v.cmd = v.angle;
            continue;
        }
        v.cmd = goal;
        if (v.moving() && v.angle >= jam_deg_[i] && v.cmd > v.angle) { jammed_[i] = true; continue; }     // blocked: the servo pushes and stalls
        // on the board's 6 V rail a servo slows down with its voltage
        const double slow = p_.power.on ? std::clamp(pow_.servo_v(i) / 6.0, 0.05, 1.2) : 1.0;
        if (v.moving()) { v.step(dt * slow, fid_, load); moved = true; }
    }
    if (moved && b >= 0) { swivel_bay_ = b; crossing_deg_[b] = swivel(); }
    // the drive runs along a rail only with both legs lined up with it
    const bool at90 = std::abs(srv_[0].angle - 90.0) < 1.5 && std::abs(srv_[1].angle - 90.0) < 1.5;
    const bool at0 = std::abs(srv_[0].angle) < 1.5 && std::abs(srv_[1].angle) < 1.5;
    if (b >= 0 && !srv_[0].moving() && !srv_[1].moving()) {
        if (at90 && !phys_->horizontal()) { phys_->set_axis(true); ++m_.swivels; }
        else if (at0 && phys_->horizontal()) { phys_->set_axis(false); ++m_.swivels; }
    }
}

// IDEAL: both motors as one DC force line at the mean duty u (up / +x); the worm self-locks
void SimHal::drive_ideal(double u, bool hold) {
    if (hold || std::abs(u) < 1e-3) {
        if (p_.self_locking) phys_->drive_hold(); else phys_->drive_free();
        return;
    }
    const bool horiz = phys_->horizontal();
    const double f_lim = stall_force_ * std::abs(u);
    const double grav = horiz ? 0.0 : weight_n();
    const bool up = !horiz && u > 0;
    const double need = p_.rolling_drag_n + (up ? grav : (!horiz && !p_.self_locking ? -grav : 0.0));
    const double frac = 1.0 - std::max(0.0, need) / f_lim;
    if (frac <= 0.0) {
        if (p_.self_locking) phys_->drive_hold(); else phys_->drive_velocity(0.0, f_lim);
    } else {
        phys_->drive_velocity(u * v0_ * frac, std::max(f_lim, grav * 1.5) + p_.rolling_drag_n);
    }
}

// REALISTIC: each worm-gear motor on its own behind its L298N channel, at its own duty u[i] (up / +x). Current =
// (PWM voltage - bridge loss - back-EMF) / R, torque = k i eta (each unit with its own k / R spread, so H1 and H2
// share the load unevenly). The robot settles at the speed where the summed pinion force meets the load (weight going
// up, drag); a self-locking worm cannot be back-driven, so gravity never helps it down and a motor that cannot lift
// simply stalls. The rotor inertia, reflected through the gearbox, makes the speed follow with the drive's mechanical
// time constant.
void SimHal::drive_realistic(const double u[2], bool hold, double dt) {
    const double r = rig_.climb_pinion_r / 1000.0;                               // m
    const bool horiz = phys_->horizontal();
    const double ua = 0.5 * (u[0] + u[1]);
    if (hold || std::abs(ua) < 1e-3) {
        v_cmd_ = 0;
        if (p_.self_locking) phys_->drive_hold(); else phys_->drive_free();
        return;
    }
    // summed force line F(v) = A - B v  (along the drive direction)
    // the L298N's loss (v0 + rd x I) sits in series with each motor: less force, slower, a dead zone at low duty
    double A = 0, B = 0;
    for (int i = 0; i < 2; ++i) {
        const WormMotor& m = mot_[i];
        const double kk = m.k * m.k_tol, rr = m.r_ohm * m.r_tol + m.drv_ohm;
        A += kk * m.eff * std::max(0.0, std::abs(u[i]) * m.bridge_v - m.drv_v0) / rr * p_.rack_eff / r;
        B += kk * kk * m.eff / rr * p_.rack_eff / (r * r);
    }
    const double load = p_.rolling_drag_n + ((!horiz && ua > 0) ? weight_n() : 0.0);
    const double v_ss = A > load ? (A - load) / B : 0.0;                         // m/s
    if (v_ss <= 0.0 && p_.self_locking) { v_cmd_ = 0; phys_->drive_hold(); return; }   // stalled: the worm holds
    const double mass = rig_.robot_kg + (carrying() ? p_.payload_kg : 0.0) + m_eff_kg_;
    const double tau = mass / B;                                                 // mechanical time constant
    const double target = std::copysign(v_ss, ua);
    v_cmd_ += (target - v_cmd_) * std::min(1.0, dt / std::max(tau, 1e-4));
    phys_->drive_velocity(v_cmd_ * 1000.0, std::max(A, weight_n() * 1.5) + p_.rolling_drag_n);
}

// sensors that depend on the pose: 49E pairs over the nearest crossing's magnets, A3144 pod switches, motor heat
void SimHal::update_sensors() {
    const double x = phys_->robot_x_mm(), z = phys_->robot_z_mm();
    int near = 0;
    for (int b = 1; b < rig_.bays; ++b) if (std::abs(x - rig_.bay_pitch * b) < std::abs(x - rig_.bay_pitch * near)) near = b;
    const double nominal[2] = {p_.h1_hall_off, p_.h2_hall_off};
    for (int i = 0; i < 2; ++i) {
        const double dx = x + nominal[i] + as_.hall_mm[i] - (rig_.bay_pitch * near + as_.magnet_mm[2 * near + i]);
        hall_[i].update(dx, z, fid_, rng_);
        for (HallSwitch& w : sw_pod_[i]) w.update(srv_[i].angle, fid_);
    }
}

void SimHal::tick(double dt) {
    t_ += dt;
    // ---- swivel: one servo per leg through its 1:2 gear (may change the rail axis); the drive is held while pods turn
    update_servos(dt);
    const bool horiz = phys_->horizontal();
    const double along0 = horiz ? phys_->robot_x_mm() : phys_->robot_z_mm();

    const bool swivelling = srv_[0].moving() || srv_[1].moving();

    // ---- drive: per-leg duty as wired -> up / +x duty. The two pinions share one rack, so the robot moves only when
    // both motors drive the same way; opposed (or one idle self-locking) worms bind, the rail ends and crooked legs block
    const double u[2] = {duty_[0] * as_.motor_pol[0], duty_[1] * as_.motor_pol[1]};
    const bool driving = std::abs(u[0]) > 1e-3 || std::abs(u[1]) > 1e-3;
    const double ua = 0.5 * (u[0] + u[1]);
    const double lim = horiz ? rig_.bay_pitch * (rig_.bays - 1) : rig_.climb_max;
    const bool lined_up = horiz ? std::abs(srv_[0].angle - 90.0) < 1.5 && std::abs(srv_[1].angle - 90.0) < 1.5
                                : std::abs(srv_[0].angle) < 1.5 && std::abs(srv_[1].angle) < 1.5;
    block_ = "";
    if (driving) {
        if (u[0] * u[1] <= 0.0 && p_.self_locking) block_ = u[0] * u[1] < 0.0 ? "motors opposed" : "one motor idle (worm locks)";
        else if (swivelling) block_ = "pods turning";
        else if (!lined_up) block_ = "legs not lined up with the rail";
        else if (ua < 0 && along0 <= 0.02) block_ = horiz ? "rail end (x = 0)" : "rail bottom";
        else if (ua > 0 && along0 >= lim - 0.02) block_ = horiz ? "rail end" : "rail top";
        if (!swivelling && !lined_up && u[0] * u[1] > 0.0)
            fault(fmt("drive blocked: legs at %.1f / %.1f deg, not lined up with the rail", srv_[0].angle, srv_[1].angle));
    }
    const bool hold = *block_ != 0;
    const double r = rig_.climb_pinion_r / 1000.0;
    const double w = hold ? 0.0 : phys_->robot_speed_mm_s() / 1000.0 / r;
    // the leg board scales its PWM to the live supply: a full command gives at most motor_v_max at the motor after the
    // bridge's fixed loss (the 4S pack would otherwise put up to ~15 V on the 12 V motors)
    const double cap = std::min(1.0, p_.motor_v_max / std::max(1.0, supply_v_ - mot_[0].drv_v0));
    const double pw[2] = {u[0] * cap, u[1] * cap};
    for (int i = 0; i < 2; ++i) {
        mot_[i].bridge_v = supply_v_;
        mot_[i].drive(duty_[i] * cap, w * as_.motor_pol[i], fid_ == Fidelity::Realistic);   // current at the real speed
    }
    if (fid_ == Fidelity::Ideal) drive_ideal(ua, hold);
    else drive_realistic(pw, hold, dt);
    double amps = 0;
    for (int i = 0; i < 2; ++i) {
        heat_[i].update(mot_[i].current * mot_[i].current * mot_[i].r_ohm * mot_[i].r_tol, dt);
        amps += std::abs(mot_[i].current);
    }
    if (!p_.power.on) supply_v_ = p_.supply_v - p_.supply_sag_v_a * amps;

    // ---- fork: open-loop step ramp. A stepper follows its steps exactly while its torque suffices: the tines get the
    // step rate as velocity plus a stiff position correction, through a motor limited to the stepper's force.
    // the driver ramps the step rate (trapezoid, like AccelStepper) at p_.fork_accel
    const double step_before = fork_cmd_steps_;
    const double spm = fork_spm_, acc = p_.fork_accel * spm;
    const double togo = fork_target_steps_ - fork_cmd_steps_;
    const double v_stop = std::sqrt(2.0 * acc * std::abs(togo));                       // fastest that still stops in time
    const double v_goal = std::copysign(std::min(fork_rate_, v_stop), togo);
    fork_rate_cur_ += std::clamp(v_goal - fork_rate_cur_, -acc * dt, acc * dt);
    if (std::abs(togo) < 1.0) { fork_rate_cur_ = 0; fork_cmd_steps_ = fork_target_steps_; }
    else fork_cmd_steps_ += std::clamp(fork_rate_cur_ * dt, -std::abs(togo), std::abs(togo));
    const double fork_cmd_mm = (fork_cmd_steps_ + fork_zero_) / spm;
    const double fork_rate_mm_s = (fork_cmd_steps_ - step_before) / dt / spm;
    fork_force_now_ = stp_.force_at(fork_rate_cur_, fid_);                       // pull-out curve in REALISTIC
    phys_->fork_force_limit(fork_force_now_);
    phys_->fork_velocity(fork_rate_mm_s + 200.0 * (fork_cmd_mm - phys_->fork_mm()));

    phys_->step(dt);

    // ---- the body board: battery, 6 V rail, servo current, chip heat
    if (p_.power.on) {
        PowerLoad l;
        for (int i = 0; i < 2; ++i) {
            l.motor_a[i] = std::abs(mot_[i].current);
            l.motor_v[i] = std::abs(mot_[i].v_terminal);
            l.driver_w[i] = mot_[i].current * mot_[i].current * p_.power.drv_ohm * 1.4;      // 1.4: hot silicon + switching
            l.servo_powered[i] = servo_us_[i] > 0;
            l.servo_moving[i] = srv_[i].moving();
            l.servo_jammed[i] = jammed_[i];
        }
        l.servo_load = p_.pod_drag_nm / (p_.servo_nm * p_.swivel_ratio);
        l.stepper_moving = fork_rate_cur_ != 0;
        l.stepper_mech_w = std::abs(phys_->fork_force_n() * fork_rate_mm_s / 1000.0) * p_.stage_ratio / p_.screw_eff;
        pow_.step(t_, dt, l);
        supply_v_ = pow_.vbat();
    }

    // ---- TMC2209 UART diagnostics (temperature flags 120 / 143 / 150 / 157 C + StallGuard4)
    {
        const double i_stp = fork_rate_cur_ != 0 ? (fork_run_a_ > 0 ? fork_run_a_ : 1.0) : (fork_hold_a_ > 0 ? fork_hold_a_ : 0.5);
        const double p_tmc = 2.0 * i_stp * i_stp * 0.22 * 1.3 + 0.10;
        tmc_est_c_ += ((p_.ambient_c + 48.4 * p_tmc) - tmc_est_c_) * (1.0 - std::exp(-dt / 34.0));
        const double tmc_c = tmc_temp_override_ >= 0.0 ? tmc_temp_override_
                           : (p_.power.on ? pow_.chip_c(PowerSystem::Tmc) : tmc_est_c_);
        const double load_frac = fork_force_now_ > 1e-3 ? std::abs(phys_->fork_force_n()) / fork_force_now_ : 0.0;
        tmc_.update(tmc_c, load_frac, fork_rate_cur_ != 0, fid_, rng_);
    }

    // ---- encoder, metrics
    const double along1 = phys_->horizontal() ? phys_->robot_x_mm() : phys_->robot_z_mm();
    const double moved = (phys_->horizontal() == horiz) ? along1 - along0 : 0.0;
    for (int i = 0; i < 2; ++i) {
        enc_[i] += moved * cfg_.drive.counts_per_mm() * as_.pinion_scale[i];
        mot_[i].encode(moved, rig_.climb_pinion_r);
    }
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
        fork_zero_ += (phys_->fork_mm() - fork_cmd_mm) * spm;   // the real driver now counts wrong
        fork_sat_t_ = 0;
    }

    // ---- rack mechanics: rail gaps at turned crossings, rail ends
    const double x = phys_->robot_x_mm(), z = phys_->robot_z_mm();
    for (int b = 0; b < rig_.bays; ++b) {
        const double bx = rig_.bay_pitch * b;
        if (!phys_->horizontal() && std::abs(x - bx) < 1.0 && z > 15.0 && std::abs(crossing_deg_[b]) > 1.0)
            fault(fmt("climbed off bay %.0f's crossing while it is turned to %.0f deg: rail gap", b, crossing_deg_[b]));
        if (phys_->horizontal() && std::abs(x - bx) < 60.0 && std::abs(x - bx) > p_.hall_window_mm && std::abs(crossing_deg_[b] - 90.0) > 1.0 && std::abs(moved) > 0)
            fault(fmt("driving into bay %.0f's crossing turned to %.0f deg: rail gap", b, crossing_deg_[b]));
    }
    if (!phys_->horizontal() && (z > rig_.climb_max + 0.2 || z < -0.6)) fault(fmt("hit the vertical rail end at z %.1f mm", z));

    // ---- sensors: 49E pairs, A3144 pod switches, fork end switches, load cell
    update_sensors();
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
