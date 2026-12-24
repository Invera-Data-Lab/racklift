// control::ThermalEstimator - REV O6 body board + drive motor virtual temperature sensor.
//
// REV O6 has no board thermistors or motor NTCs. This estimator runs the 14 x 12 thermal resistance matrix
// (K/W) and per-part time constants (s) generated from the copper heat map (pcb/thermal_estimator.py,
// docs/hardware/thermal_estimator.md, still air, 25 C room), plus a first-order can model for H1/H2 motors:
//   target_i = T_amb + sum_j R[i][j] * P_j
//   T_i += (target_i - T_i) * (1 - exp(-dt / tau_i))
// Plain C++ (no I/O, no external libraries) so the ESP32 firmware builds it identically.
#pragma once
#include <array>

namespace rl::control {

struct BoardPowerInput {
    double vbat_v = 14.8;
    double motor_a[2] = {0.0, 0.0};            // |estimated motor current| H1, H2 (A)
    bool servo_powered[2] = {false, false};
    bool servo_moving[2] = {false, false};
    bool servo_jammed[2] = {false, false};
    double stepper_run_a = 1.0;
    double stepper_hold_a = 0.5;
    bool stepper_moving = false;
};

struct ThermalSummary {
    const char* hottest_name = "U_ESP";
    double hottest_c = 25.0;
    double hottest_limit_c = 85.0;
    double min_margin_c = 60.0;                // smallest (limit_c - temp_c) across all 14 board parts
    bool over_warn = false;                    // any board part within 15 C of its limit
    bool over_limit = false;                   // any board part >= its limit
};

class ThermalEstimator {
public:
    enum Source {
        S_U_6V = 0, S_D2, S_L2, S_U_M1, S_U_M2, S_U_TMC,
        S_U_LDO, S_U_5V, S_D_5V, S_Q_REV, S_L1, S_U_ESP,
        NUM_SOURCES
    };
    enum Part {
        P_U_TMC = 0, P_U_M1, P_U_M2, P_U_6V, P_D2, P_L2, P_L1,
        P_U_5V, P_U_LDO, P_Q_REV, P_U_ESP, P_C_6IN4, P_C_VBAT, P_C_6OUT1,
        NUM_PARTS
    };

    explicit ThermalEstimator(double ambient_c = 25.0);

    void reset(double ambient_c = 25.0);
    void step(double dt, const BoardPowerInput& in);
    void step_watts(double dt, const std::array<double, NUM_SOURCES>& watts, const double motor_a[2]);

    double part_c(int p) const { return (p >= 0 && p < NUM_PARTS) ? temp_c_[p] : ambient_c_; }
    double motor_c(int leg) const { return (leg == 0 || leg == 1) ? motor_c_[leg] : ambient_c_; }
    double peak_board_c() const { return peak_board_c_; }
    ThermalSummary summary() const;

    static const char* part_name(int p);
    static double part_limit_c(int p);
    static double part_tau_s(int p);

    // Estimate motor current (A) from DRV8871 duty, VBAT, and measured pinion linear speed (mm/s)
    // (REV O6 DRV8871 has no current-sense output pin).
    static double estimate_motor_current_a(double duty, double vbat_v, double speed_mm_s);

private:
    double ambient_c_ = 25.0;
    std::array<double, NUM_PARTS> temp_c_{};
    double motor_c_[2] = {25.0, 25.0};
    double peak_board_c_ = 25.0;
};

}  // namespace rl::control
