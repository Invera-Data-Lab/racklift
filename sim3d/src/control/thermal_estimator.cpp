#include "control/thermal_estimator.hpp"

#include <algorithm>
#include <cmath>

namespace rl::control {

namespace {

// Exact firmware table from docs/hardware/thermal_estimator.md (pcb/thermal_estimator.py, REV O6 still air, 25 C room)
constexpr const char* PART_NAMES[ThermalEstimator::NUM_PARTS] = {
    "U_TMC", "U_M1", "U_M2", "U_6V", "D2", "L2", "L1",
    "U_5V", "U_LDO", "Q_REV", "U_ESP", "C_6IN4", "C_VBAT", "C_6OUT1"
};

// Datasheet limits (docs/hardware/datasheet_notes.json "limits", dashboard Datasheets page). D2 (SS54B) and U_LDO are rated
// 150 C; 125 C is kept here on purpose: a hot Schottky leaks more and this is only an estimate.
constexpr double PART_LIMITS[ThermalEstimator::NUM_PARTS] = {
    143.0, 150.0, 150.0, 125.0, 125.0, 100.0, 100.0,
    125.0, 125.0, 150.0, 85.0, 85.0, 105.0, 105.0
};

constexpr double PART_TAUS[ThermalEstimator::NUM_PARTS] = {
    34.0, 120.0, 116.0, 220.0, 148.0, 268.0, 392.0,
    294.0, 174.0, 242.0, 278.0, 230.0, 288.0, 370.0
};

// Rows: watched parts (14); Columns: heat sources (12) =
//   [U_6V, D2, L2, U_M1, U_M2, U_TMC, U_LDO, U_5V, D_5V, Q_REV, L1, U_ESP]
constexpr double R_MAT[ThermalEstimator::NUM_PARTS][ThermalEstimator::NUM_SOURCES] = {
    // U_TMC
    { 4.0,  3.2,  2.9,  2.5,  1.7, 48.4,  2.3,  3.1,  2.0,  2.4,  2.9,  6.4},
    // U_M1
    { 1.9,  2.0,  1.9, 45.3,  8.4,  2.5,  3.8,  1.6,  3.2,  2.6,  1.6,  6.2},
    // U_M2
    { 2.4,  2.7,  2.8,  8.4, 46.9,  1.7,  6.8,  2.1,  6.2,  4.3,  2.2,  2.8},
    // U_6V
    {25.9, 14.5, 11.8,  1.9,  2.4,  4.0,  5.1, 11.1,  5.2,  7.3, 10.3,  2.0},
    // D2
    {14.5, 53.0, 20.1,  2.0,  2.7,  3.2,  6.1, 11.6,  6.5,  9.6, 11.3,  1.8},
    // L2
    {11.8, 20.1, 38.8,  1.9,  2.8,  2.9,  6.1, 12.5,  6.8, 10.1, 12.6,  1.7},
    // L1
    {10.3, 11.3, 12.6,  1.6,  2.2,  2.9,  4.7, 28.7,  5.3,  7.4, 47.3,  1.5},
    // U_5V
    {11.1, 11.6, 12.5,  1.6,  2.1,  3.1,  4.6,100.7,  5.1,  7.2, 28.7,  1.6},
    // U_LDO
    { 5.1,  6.1,  6.1,  3.8,  6.8,  2.3,117.8,  4.6, 14.1, 10.3,  4.7,  2.1},
    // Q_REV
    { 7.3,  9.6, 10.1,  2.6,  4.3,  2.4, 10.3,  7.2, 12.3, 55.7,  7.4,  1.8},
    // U_ESP
    { 2.0,  1.8,  1.7,  6.2,  2.8,  6.4,  2.1,  1.6,  1.8,  1.8,  1.5, 45.2},
    // C_6IN4
    {13.5, 20.6, 15.6,  2.4,  3.4,  3.3,  7.7,  9.9,  7.9, 12.1,  9.8,  2.0},
    // C_VBAT
    { 8.2,  9.7,  9.2,  3.5,  5.2,  3.1, 14.4,  6.6, 10.8, 12.7,  6.7,  2.4},
    // C_6OUT1
    { 8.2, 10.6, 12.7,  2.0,  3.4,  2.3,  7.3, 11.7,  9.6, 12.3, 13.0,  1.5},
};

// 370 worm-gear motor + DRV8871 nominal constants (matches sim3d/config/robot.json & devices.hpp)
constexpr double MOT_R_OHM = 8.6;
constexpr double DRV_R_OHM = 0.565;
constexpr double MOT_PATH_OHM = 0.14;      // real copper + cable loop from pcb/system_power.py (0.139 ohm)
constexpr double MOT_K_NM_A = 1.146;       // 12 V / (100 rpm * 2 pi / 60)
constexpr double PINION_R_M = 0.0105;      // 10.5 mm 14T M1.5 pinion
constexpr double MOT_RTH_KW = 20.0;        // 370 motor can thermal resistance
constexpr double MOT_TAU_S = 300.0;        // Rth * Cth = 20 * 15 = 300 s
constexpr double WARN_MARGIN_C = 15.0;     // warn when within 15 C of part limit

}  // namespace

ThermalEstimator::ThermalEstimator(double ambient_c) { reset(ambient_c); }

void ThermalEstimator::reset(double ambient_c) {
    ambient_c_ = ambient_c;
    temp_c_.fill(ambient_c);
    motor_c_[0] = motor_c_[1] = ambient_c;
    peak_board_c_ = ambient_c;
}

double ThermalEstimator::estimate_motor_current_a(double duty, double vbat_v, double speed_mm_s) {
    const double d = std::clamp(duty, -1.0, 1.0);
    if (std::abs(d) < 1e-3) return 0.0;
    // REV O6 caps effective motor PWM voltage to 12 V nominal on a 4S pack
    const double cap = std::min(1.0, 12.0 / std::max(1.0, vbat_v));
    const double v_pwm = d * cap * vbat_v;
    const double w_out = (speed_mm_s / 1000.0) / PINION_R_M;
    const double emf = MOT_K_NM_A * w_out;
    const double i = (v_pwm - emf) / (MOT_R_OHM + DRV_R_OHM + MOT_PATH_OHM);
    // DRV8871 ILIM = 24 kOhm -> 2.67 A hard chop limit
    return std::clamp(std::abs(i), 0.0, 2.67);
}

void ThermalEstimator::step(double dt, const BoardPowerInput& in) {
    if (dt <= 0.0) return;
    const double vbat = std::max(8.0, in.vbat_v);
    std::array<double, NUM_SOURCES> w{};

    // 1. 6 V XL4015 rail (servos)
    double i6 = 0.0;
    for (int i = 0; i < 2; ++i) {
        if (!in.servo_powered[i]) i6 += 0.01;
        else if (in.servo_jammed[i]) i6 += 3.0;
        else if (in.servo_moving[i]) i6 += 0.70;
        else i6 += 0.05;
    }
    const double d6 = std::clamp(6.13 / vbat, 0.1, 0.95);
    w[S_U_6V] = d6 * i6 * 0.55 + 0.04 * i6 * i6 + 0.12;
    w[S_D2]   = (1.0 - d6) * i6 * 0.52;
    w[S_L2]   = i6 * i6 * 0.055 + 0.04;

    // 2. DRV8871 drive channels (H1, H2)
    w[S_U_M1] = in.motor_a[0] * in.motor_a[0] * DRV_R_OHM * 1.4;
    w[S_U_M2] = in.motor_a[1] * in.motor_a[1] * DRV_R_OHM * 1.4;

    // 3. TMC2209 stepper driver (two coils, RDSon ~ 0.22 ohm/bridge + switching)
    const double i_stp = in.stepper_moving ? in.stepper_run_a : in.stepper_hold_a;
    w[S_U_TMC] = 2.0 * i_stp * i_stp * 0.22 * 1.3 + 0.10;

    // 4. 5 V TPS54302 + AP2112K-3.3 + ESP32-WROOM-32E logic baseline
    w[S_U_ESP] = 0.65;
    w[S_U_LDO] = 0.35;
    w[S_D_5V]  = 0.15;
    w[S_U_5V]  = 0.14;
    w[S_L1]    = 0.05;

    // 5. AO4407A reverse-polarity P-FET carrying total battery current
    const double p_load = 6.13 * i6 + 5.1 * 0.35 + (in.motor_a[0] + in.motor_a[1]) * 12.0 + 2.0 * i_stp * i_stp * 1.5;
    const double ibat = p_load / (vbat * 0.88);
    w[S_Q_REV] = ibat * ibat * 0.035;

    step_watts(dt, w, in.motor_a);
}

void ThermalEstimator::step_watts(double dt, const std::array<double, NUM_SOURCES>& watts, const double motor_a[2]) {
    if (dt <= 0.0) return;
    for (int i = 0; i < NUM_PARTS; ++i) {
        double target = ambient_c_;
        for (int j = 0; j < NUM_SOURCES; ++j) target += R_MAT[i][j] * watts[j];
        const double alpha = 1.0 - std::exp(-dt / PART_TAUS[i]);
        temp_c_[i] += (target - temp_c_[i]) * alpha;
        peak_board_c_ = std::max(peak_board_c_, temp_c_[i]);
    }
    const double m_alpha = 1.0 - std::exp(-dt / MOT_TAU_S);
    for (int k = 0; k < 2; ++k) {
        const double p_mot = motor_a[k] * motor_a[k] * MOT_R_OHM;
        const double target = ambient_c_ + MOT_RTH_KW * p_mot;
        motor_c_[k] += (target - motor_c_[k]) * m_alpha;
    }
}

ThermalSummary ThermalEstimator::summary() const {
    ThermalSummary s;
    double worst_margin = 1e9;
    int worst_i = 0;
    for (int i = 0; i < NUM_PARTS; ++i) {
        const double margin = PART_LIMITS[i] - temp_c_[i];
        if (margin < worst_margin) { worst_margin = margin; worst_i = i; }
    }
    s.hottest_name = PART_NAMES[worst_i];
    s.hottest_c = temp_c_[worst_i];
    s.hottest_limit_c = PART_LIMITS[worst_i];
    s.min_margin_c = worst_margin;
    s.over_warn = worst_margin <= WARN_MARGIN_C;
    s.over_limit = worst_margin <= 0.0;
    return s;
}

const char* ThermalEstimator::part_name(int p) {
    return (p >= 0 && p < NUM_PARTS) ? PART_NAMES[p] : "?";
}
double ThermalEstimator::part_limit_c(int p) {
    return (p >= 0 && p < NUM_PARTS) ? PART_LIMITS[p] : 100.0;
}
double ThermalEstimator::part_tau_s(int p) {
    return (p >= 0 && p < NUM_PARTS) ? PART_TAUS[p] : 100.0;
}

}  // namespace rl::control
