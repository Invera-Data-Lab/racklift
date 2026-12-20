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
    const double v = std::clamp(duty, -1.0, 1.0) * v_supply;     // PWM average voltage from the bridge
    const double v0 = with_driver ? drv_v0 : 0.0, rd = with_driver ? drv_ohm : 0.0;
    // the bridge loses v0 + rd x I while it drives current; below v0 nothing reaches the motor (dead zone)
    const double emf = kk * w_out;
    double i = 0.0;
    if (v - emf > v0) i = (v - emf - v0) / (rr + rd);
    else if (v - emf < -v0) i = (v - emf + v0) / (rr + rd);
    current = std::clamp(i, -v_supply / rr, v_supply / rr);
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

// ------------------------------------------------------------------ stepper
double Stepper::force_at(double steps_per_s, Fidelity f) const {
    if (f == Fidelity::Ideal) return hold_force_n;
    const double rps = std::abs(steps_per_s) / steps_per_rev;
    return hold_force_n / (1.0 + rps / rps_half);                 // pull-out torque falls with speed
}

// ------------------------------------------------------------------ load cell
void LoadCell::update(double t, double true_g, Fidelity f, Rng& rng) {
    if (f == Fidelity::Ideal) { value_g = true_g; raw = long(true_g * counts_per_g); return; }
    if (last_sample >= 0 && t - last_sample < 1.0 / rate_hz) return;   // HX711 holds its last conversion
    last_sample = t;
    value_g = true_g + noise_g * rng.gauss();
    raw = long(std::lround(value_g * counts_per_g));
}

// ------------------------------------------------------------------ Hall sensor
void HallSensor::update(double dx_mm, double dz_mm, Fidelity f) {
    const double d = std::hypot(dx_mm + (f == Fidelity::Realistic ? offset_mm : 0.0), dz_mm);
    if (f == Fidelity::Ideal) { state = d <= on_mm; return; }
    if (!state && d <= on_mm) state = true;                       // hysteresis: on closer than off
    else if (state && d >= off_mm) state = false;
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
