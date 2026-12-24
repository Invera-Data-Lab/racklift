// sim::PowerSystem - the body board's electrical side: battery, copper, 6 V and 5 V converters, servo current, chip heat.
//
// What it is: a reusable model stepped once per physics tick (it sub-steps the 6 V rail at 50 us). SimHal owns one and
// uses it when enabled (racklift_sim --power): the battery voltage then feeds the motors, and the 6 V rail the servos.
//   battery   open-circuit voltage from the charge left, series resistance (cells, BMS, fuse, switch, wires), a slow
//             polarisation part, BMS cut-off
//   6 V rail  XL4015: average current limit, 2240 uF, voltage loop; what each servo sees is lower by its copper + cable
//   servos    TD-8125MG: idle, running, start and stall current (stall falls with the voltage)
//   heat      each chip = still air + the whole board's heat (minutes) + its own (seconds); resistances fitted to the
//             copper heat map of pcb/body_board_O4/copper_test.py
// What it expects: PowerParams from sim3d/config/robot.json "power" (values marked ESTIMATE need measuring).
#pragma once
#include <string>
#include <vector>

namespace rl::sim {

struct PowerParams {
    bool on = false;
    int cells = 4, parallel = 1;
    double cell_ah = 2.5, cell_r = 0.025, wire_r = 0.07, polar_r = 0.02, polar_tau = 30, start_soc = 1.0, cutoff_v = 12.0;
    double drv_v0 = 0.0, drv_ohm = 0.565, drv_limit_a = 2.67, motor_path_ohm = 0.139;     // DRV8871 (path: pcb/system_power.py)
    double v6_set = 6.125, v6_limit_a = 6.5, v6_cap_f = 2.24e-3, servo_path_ohm = 0.20;
    double servo_idle_a = 0.04, servo_run_a = 0.26, servo_stall_a = 3.0, servo_start_s = 0.06, servo_start_frac = 0.6;
    double stepper_run_a = 1.0, stepper_hold_a = 0.5, stepper_ohm = 1.5, tmc_ohm = 0.44;
    double logic_a = 0.13, radio_a = 0.35, sensors_a = 0.06;
    double ambient_c = 25, board_k_w = 5.3, board_j_k = 50, chip_tau = 10;
};

struct PowerLoad {                       // what the robot asks for in this tick
    double motor_a[2] = {0, 0}, motor_v[2] = {0, 0}, driver_w[2] = {0, 0};   // |current|, |terminal volts|, bridge heat
    bool servo_powered[2] = {false, false}, servo_moving[2] = {false, false}, servo_jammed[2] = {false, false};
    double servo_load = 0;               // drag / torque while turning
    bool stepper_moving = false;
    double stepper_mech_w = 0;
};

class PowerSystem {
public:
    enum Chip { Buck6, Diode6, Drv1, Drv2, Tmc, Ldo, CHIPS };
    static const char* chip_name(int c);
    static double chip_limit_c(int c);   // highest junction temperature of the part

    void init(const PowerParams& p);
    void step(double t, double dt, const PowerLoad& l);

    const PowerParams& params() const { return p_; }
    double vbat() const { return vbat_; }
    double ibat() const { return ibat_; }
    double v6() const { return v6_; }
    double i6() const { return i6_; }
    double servo_v(int i) const { return v6_ - i_servo_[i] * p_.servo_path_ohm; }
    double servo_a(int i) const { return i_servo_[i]; }
    double soc() const { return soc_; }
    double chip_c(int c) const { return p_.ambient_c + board_ + own_[c]; }
    double board_c() const { return p_.ambient_c + board_; }
    double used_wh() const { return wh_; }
    bool cut_off() const { return cut_; }

    // extremes since init (a tick's worst moment, not its average)
    double vbat_min = 99, v6_min = 99, servo_v_min = 99, v5_ok = 1, ibat_max = 0, i6_max = 0, chip_max[CHIPS] = {};
    double t_ibat_max = 0, t_v6_min = 0, t_vbat_min = 0;

private:
    PowerParams p_;
    double soc_ = 1, polar_ = 0, vbat_ = 0, ibat_ = 0, v6_ = 0, i6_ = 0, integ_ = 0, wh_ = 0, start_t_[2] = {0, 0};
    double i_servo_[2] = {0, 0}, board_ = 0, own_[CHIPS] = {};
    bool cut_ = false;
};

}  // namespace rl::sim
