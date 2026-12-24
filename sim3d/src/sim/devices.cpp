#include "sim/devices.hpp"

#include <algorithm>
#include <cmath>

namespace rl::sim {

double Rng::uniform() {
    s ^= s << 13; s ^= s >> 7; s ^= s << 17;                     // xorshift64
    return double(s >> 11) * (1.0 / 9007199254740992.0);
}
double Rng::gauss() {                                            // Box-Muller
    const double u1 = std::max(uniform(), 1e-12), u2 = uniform();
    return std::sqrt(-2.0 * std::log(u1)) * std::cos(6.283185307179586 * u2);
}

// ------------------------------------------------------------------ worm-gear motor + encoder
void WormMotor::drive(double duty, double w_out, bool with_driver) {
    const double kk = k * k_tol, rr = r_ohm * r_tol;
    const double v = std::clamp(duty, -1.0, 1.0) * bridge_v;     // PWM average voltage from the bridge (battery x duty)
    const double v0 = with_driver ? drv_v0 : 0.0, rd = with_driver ? drv_ohm : 0.0;
    // the bridge loses v0 + rd x I while it drives current; below v0 nothing reaches the motor (dead zone)
    const double emf = kk * w_out;
    double i = 0.0;
    if (v - emf > v0) i = (v - emf - v0) / (rr + rd);
    else if (v - emf < -v0) i = (v - emf + v0) / (rr + rd);
    current = std::clamp(i, -bridge_v / rr, bridge_v / rr);
    v_terminal = emf + current * rr;
    driver_w = std::abs(current) * (v0 + rd * std::abs(current));
    torque = kk * current * eff;                                  // worm efficiency on the forward path
}

double WormMotor::counts_per_mm(double pinion_r_mm) const {
    return 4.0 * ppr * ratio / (2.0 * M_PI * pinion_r_mm);
}

void WormMotor::encode(double travel_mm, double pinion_r_mm) {
    counts += travel_mm * pitch_tol * counts_per_mm(pinion_r_mm); // pitch_tol: printed pinion slightly off size
}

long WormMotor::read() const { return long(std::floor(counts)); }

// ------------------------------------------------------------------ servo
void Servo::step(double dt, Fidelity f, double load_frac) {
    if (f == Fidelity::Ideal) {
        angle += std::clamp(cmd - angle, -speed_dps * dt, speed_dps * dt);
        return;
    }
    const double err = cmd - angle;
    if (std::abs(err) <= deadband_deg * 0.5) return;              // inside the deadband the servo does not move
    const double rate = speed_dps * speed_tol * std::clamp(1.0 - load_frac, 0.2, 1.0);
    const double step = std::clamp(err, -rate * dt, rate * dt);
    angle += step;
    if (std::abs(cmd - angle) < deadband_deg * 0.5) angle = cmd - std::copysign(deadband_deg * 0.45, err);   // settles at the band edge
}

bool Servo::moving() const { return std::abs(cmd - angle) > deadband_deg; }

// ------------------------------------------------------------------ stepper & TMC2209 UART diagnostics
double Stepper::force_at(double steps_per_s, Fidelity f) const {
    if (f == Fidelity::Ideal) return hold_force_n;
    const double rps = std::abs(steps_per_s) / steps_per_rev;
    return hold_force_n / (1.0 + rps / rps_half);                 // pull-out torque falls with speed
}

void Tmc2209::update(double chip_temp_c, double load_frac, bool moving, Fidelity f, Rng& rng) {
    temp_c = chip_temp_c;
    const double hyst = (f == Fidelity::Realistic) ? 5.0 : 0.0;
    // TMC2209 DRV_STATUS thermal ladder: t120 (OTPW), t143 (OT shutdown), t150, t157
    if (!otpw && chip_temp_c >= 120.0) otpw = true;
    else if (otpw && chip_temp_c < 120.0 - hyst) otpw = false;
    if (!ot && chip_temp_c >= 143.0) ot = true;
    else if (ot && chip_temp_c < 143.0 - hyst) ot = false;
    ot_level_c = chip_temp_c >= 157.0 ? 157 : chip_temp_c >= 150.0 ? 150 : ot ? 143 : otpw ? 120 : 0;

    // StallGuard4: SG_RESULT (0..510) drops toward 0 as load_frac approaches 1.0 (only meaningful while stepping)
    const double lf = std::clamp(load_frac, 0.0, 1.0);
    double sg = moving ? 420.0 * (1.0 - 0.92 * lf) : 255.0;
    if (f == Fidelity::Realistic && moving) sg += 6.0 * rng.gauss();
    sg_result = std::clamp(int(std::lround(sg)), 0, 510);
    stallguard = moving && (sg_result <= int(sg_thresh));
}

// ------------------------------------------------------------------ load cell
void LoadCell::update(double t, double true_g, Fidelity f, Rng& rng) {
    if (f == Fidelity::Ideal) { value_g = true_g; raw = long(true_g * counts_per_g); return; }
    if (last_sample >= 0 && t - last_sample < 1.0 / rate_hz) return;   // HX711 holds its last conversion
    last_sample = t;
    value_g = true_g + noise_g * rng.gauss();
    raw = long(std::lround(value_g * counts_per_g));
}

// ------------------------------------------------------------------ 49E pair (P08)
// Each IC sees the magnet's field as a bell over distance: V = 2.5 + zero + peak * exp(-(d / sigma)^2). IC A sits
// spacing / 2 on the -x side of the pair's centre, B on the +x side, so V_A - V_B crosses ~0 over the magnet and is
// close to linear for a few mm either side (~0.43 V/mm with the defaults).
void LinearHall::update(double dx_mm, double dz_mm, Fidelity f, Rng& rng) {
    for (int ic = 0; ic < 2; ++ic) {
        const double pos = dx_mm + (ic == 0 ? -0.5 : 0.5) * spacing_mm;
        const double d2 = (pos * pos + dz_mm * dz_mm) / (sigma_mm * sigma_mm);
        double val = 2.5 + zero_v[ic] + peak_v * std::exp(-d2);
        if (f == Fidelity::Realistic) val += noise_v * rng.gauss();
        v[ic] = std::clamp(val, 0.0, 5.0);
    }
}

// ------------------------------------------------------------------ A3144 switch (P09)
void HallSwitch::update(double pod_deg, Fidelity f) {
    const double d = std::abs(pod_deg - at_deg);
    if (f == Fidelity::Ideal) { state = d <= window_deg; return; }
    if (!state && d <= window_deg) state = true;
    else if (state && d > window_deg + hyst_deg) state = false;
}

// ------------------------------------------------------------------ motor thermal model
void Thermal::update(double watts, double dt) {
    temp_c += (watts - (temp_c - ambient_c) / rth_k_w) / cth_j_k * dt;
}

// ------------------------------------------------------------------ limit switch
void LimitSwitch::update(double t, double travel_to_end_mm, Fidelity f, Rng& rng) {
    if (f == Fidelity::Ideal) { state = travel_to_end_mm <= trip_mm; return; }
    bool target = settled;
    if (!settled && travel_to_end_mm <= trip_mm) target = true;
    else if (settled && travel_to_end_mm >= trip_mm + hyst_mm) target = false;
    if (target != settled) { settled = target; edge_t = t; }
    state = (edge_t >= 0 && t - edge_t < bounce_s) ? rng.uniform() < 0.5 : settled;   // contact bounce after an edge
}

}  // namespace rl::sim
