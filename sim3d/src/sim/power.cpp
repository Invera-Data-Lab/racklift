#include "sim/power.hpp"

#include <algorithm>
#include <cmath>

namespace rl::sim {

namespace {
// Li-ion NMC cell, open circuit, 0 .. 100 % in steps of 10 %
double ocv(double soc) {
    static const double v[11] = {3.00, 3.40, 3.52, 3.60, 3.65, 3.70, 3.78, 3.87, 3.96, 4.06, 4.18};
    const double x = std::clamp(soc, 0.0, 1.0) * 10.0;
    const int i = std::min(9, int(x));
    return v[i] + (v[i + 1] - v[i]) * (x - i);
}
// own heating above the board, K per W (fitted to the copper heat map): Buck6, Diode6, Drv1, Drv2, Tmc, Ldo
constexpr double OWN_K_W[PowerSystem::CHIPS] = {28, 60, 28, 29, 40, 115};
}  // namespace

const char* PowerSystem::chip_name(int c) {
    static const char* n[] = {"6 V converter", "diode D2", "motor driver H1", "motor driver H2", "stepper driver", "3.3 V regulator"};
    return n[c];
}
// datasheet limits, the same as the board heat map (pcb/thermal_map.py LIMITS): DRV8871 150 C junction, TMC2209 shuts down
// at 143 C, SS54 (D2), AP2112K, XL4015 and the rest 125 C
double PowerSystem::chip_limit_c(int c) { return c == Drv1 || c == Drv2 ? 150 : c == Tmc ? 143 : 125; }

void PowerSystem::init(const PowerParams& p) {
    p_ = p;
    soc_ = p.start_soc;
    vbat_ = p.cells * ocv(soc_);
    v6_ = p.v6_set;
    for (double& c : chip_max) c = p.ambient_c;
}

void PowerSystem::step(double t, double dt, const PowerLoad& l) {
    // ---- servos
    for (int i = 0; i < 2; ++i) {
        const double stall = p_.servo_stall_a * std::max(0.0, v6_) / 6.0;
        const bool turning = l.servo_powered[i] && l.servo_moving[i] && !l.servo_jammed[i];
        start_t_[i] = turning ? start_t_[i] + dt : 0.0;
        double a = p_.servo_idle_a;
        if (l.servo_powered[i] && l.servo_jammed[i]) a = stall;
        else if (turning) {
            a = p_.servo_run_a + (stall - p_.servo_run_a) * std::clamp(l.servo_load, 0.0, 1.0);
            if (start_t_[i] < p_.servo_start_s) a = std::max(a, stall * p_.servo_start_frac);
        }
        i_servo_[i] = a;
    }
    // ---- 6 V rail: voltage loop with the chip's current limit into 2240 uF
    const double load6 = i_servo_[0] + i_servo_[1];
    const int n = std::max(1, int(std::lround(dt / 50e-6)));
    const double h = dt / n, kp = 20.0, ki = 2.0e4;
    double sum = 0, lo = v6_, hi = 0;
    for (int k = 0; k < n; ++k) {
        const double e = p_.v6_set - v6_, want = kp * e + integ_;
        i6_ = std::clamp(want, 0.0, p_.v6_limit_a);
        if (i6_ == want || (want > i6_ && e < 0) || (want < i6_ && e > 0)) integ_ += ki * e * h;
        v6_ += (i6_ - load6) / p_.v6_cap_f * h;
        sum += i6_; lo = std::min(lo, v6_); hi = std::max(hi, i6_);
    }
    const double i6 = sum / n, duty6 = std::clamp((v6_ + 0.5) / std::max(8.0, vbat_), 0.0, 1.0);
    if (lo < v6_min) { v6_min = lo; t_v6_min = t; }
    for (int i = 0; i < 2; ++i) if (l.servo_powered[i]) servo_v_min = std::min(servo_v_min, lo - i_servo_[i] * p_.servo_path_ohm);
    i6_max = std::max(i6_max, hi);
    // ---- losses in the chips
    double w[CHIPS] = {};
    w[Buck6] = i6 * i6 * 0.08 * 1.3 * duty6 + 0.5 * vbat_ * i6 * 60e-9 * 180e3 + 0.05;
    w[Diode6] = 0.5 * i6 * (1 - duty6);
    const double coil_w = i6 * i6 * 0.03;
    w[Drv1] = l.driver_w[0] + 0.05; w[Drv2] = l.driver_w[1] + 0.05;
    const double is = l.stepper_moving ? p_.stepper_run_a : p_.stepper_hold_a;
    w[Tmc] = 2 * is * is * p_.tmc_ohm + 0.15;
    const bool radio = std::fmod(t, 0.1) < 0.005;                               // ESP-NOW bursts
    const double i33 = radio ? p_.radio_a : p_.logic_a, i5 = i33 + p_.sensors_a;
    w[Ldo] = 1.4 * i33;
    const double w5 = 0.15 + 0.35 * i33;                                        // 5 V converter + D_5V
    // ---- battery: all the power, back through its resistance
    double p_out = v6_ * i6 + w[Buck6] + w[Diode6] + coil_w + 5.1 * i5 + w5 + 2 * is * is * p_.stepper_ohm + w[Tmc] + l.stepper_mech_w;
    for (int i = 0; i < 2; ++i) p_out += l.motor_v[i] * l.motor_a[i] + w[Drv1 + i] + l.motor_a[i] * l.motor_a[i] * p_.motor_path_ohm;
    const double r = p_.cells * p_.cell_r / p_.parallel + p_.wire_r, e = p_.cells * ocv(soc_) - polar_;
    const double disc = e * e - 4 * r * p_out;
    ibat_ = disc > 0 ? (e - std::sqrt(disc)) / (2 * r) : e / (2 * r);
    vbat_ = e - ibat_ * r;
    polar_ += (ibat_ * p_.cells * p_.polar_r / p_.parallel - polar_) * dt / p_.polar_tau;
    soc_ -= ibat_ * dt / 3600.0 / (p_.cell_ah * p_.parallel);
    wh_ += e * ibat_ * dt / 3600.0;
    if (vbat_ < p_.cutoff_v || soc_ <= 0) cut_ = true;
    if (vbat_ < vbat_min) { vbat_min = vbat_; t_vbat_min = t; }
    if (ibat_ > ibat_max) { ibat_max = ibat_; t_ibat_max = t; }
    // ---- heat
    double total = coil_w + w5;
    for (double x : w) total += x;
    board_ += (total * p_.board_k_w - board_) * dt / (p_.board_k_w * p_.board_j_k);
    for (int c = 0; c < CHIPS; ++c) {
        own_[c] += (w[c] * OWN_K_W[c] - own_[c]) * dt / p_.chip_tau;
        chip_max[c] = std::max(chip_max[c], chip_c(c));
    }
}

}  // namespace rl::sim
