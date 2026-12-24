// control::Config - everything the controller needs to know about the rack and the robot's drives.
//
// Defaults match the current CAD (cad/params_v3.py, robot_rig.json "constants") and the parts in
// docs/SHOPPING_LIST.md. The sim overwrites them from robot_rig.json + sim3d/config/robot.json; the firmware will
// compile them in. Values marked ESTIMATE need measuring on the real robot.
#pragma once
#include <array>
#include <cmath>

namespace rl::control {

struct RackGeometry {
    double bay_pitch = 76 * M_PI * 1.5;                     // 358.14 mm: x of bay b = b * bay_pitch
    int bays = 2;
    std::array<double, 4> shelves_z{0.0, 173.0, 346.0, 519.0};   // robot z at each shelf (z = 0: on the crossings)
    double climb_max = 535.0;
    double fork_reach = 240.0;
    double pick_lift = 10.0;                                // lift under the load after the tines are in
    double bay_x(int b) const { return b * bay_pitch; }
};

struct DriveConfig {
    double pinion_r = 10.5;                                 // 14T module 1.5
    double counts_per_output_rev = 3960.0;                  // ESTIMATE: 11 PPR Hall x 4 edges x ~90:1 worm gearbox
    double max_speed = 90.0;                                // mm/s commanded cruise (motor no-load: ~110 mm/s)
    double accel = 250.0;                                   // mm/s2
    double pos_tol = 0.4;                                   // mm, arrived
    double kp_vel = 0.012;                                  // duty per mm/s of velocity error
    double ki_vel = 0.04;
    double stall_time = 0.8;                                // s at high duty without motion -> fault
    double encoder_mismatch_mm = 3.0;                       // H1 vs H2 encoders further apart -> slip / broken coupling
    double counts_per_mm() const { return counts_per_output_rev / (2.0 * M_PI * pinion_r); }
};

struct SwivelConfig {
    double servo_s_per_60deg = 0.16;                        // TD-8125MG at 6 V (servo output)
    double gear_ratio = 2.0;                                // 20T servo : 40T pod
    double settle_s = 0.25;
    double jam_cooldown_s = 30.0;                           // no new swivel for this long after a jam (2 stalled servos: 6 A on a 5 A supply)
    double move_time(double pod_deg) const { return std::abs(pod_deg) / 60.0 * servo_s_per_60deg * gear_ratio + settle_s; }
};

struct ForkConfig {
    double steps_per_rev = 200 * 8;                         // 1.8 deg stepper, 1/8 microstep
    double lead_mm = 8.0;                                   // T8 lead screw (CNC4759-A): ESTIMATE, check 2 / 8 mm
    double stage_ratio = 2.0;                               // tines move 2x the nut (1:2 rack-pinion)
    double max_speed = 120.0;                               // mm/s at the tines
    // TMC2209 coil current (RMS), set over its UART at start-up. Board heat model (pcb/thermal_map.py): 1.0 A keeps the chip
    // at about 81 C in still air, 1.7 A takes it to about 162 C (over its 143 C shutdown), so the controller never sets more
    // than max_current_a whatever the config says
    double run_current_a = 1.0, hold_current_a = 0.5;
    static constexpr double max_current_a = 1.2;
    double steps_per_mm() const { return steps_per_rev / (lead_mm * stage_ratio); }
};

struct Config {
    RackGeometry rack;
    DriveConfig drive;
    SwivelConfig swivel;
    ForkConfig fork;
    double load_present_g = 50.0;                           // load cell above this = carrying a load
    double debounce_s = 0.010;                              // switches and Hall inputs must be stable this long
    // calibration + diagnostics
    double cal_ref_load_g = 500.0;                          // reference load used for the load-cell span (on b0 s1)
    double hot_c = 75.0, cool_c = 60.0;                     // motor temperature: pause above hot_c until below cool_c
    double servo_us_min = 500.0, servo_us_max = 2500.0;     // PWM range the servos accept
    double servo_us_at_0 = 600.0;                           // nominal pulse for pod 0 deg (horn fitted true)
    double servo_us_per_pod_deg = 20.0;                     // nominal: 180 deg servo over 1800 us, 1:2 to the pod
    double centre_tol_mm = 0.3;                             // horizontal centring on a crossing (49E)
    double hall_present_v = 0.25;                           // 49E pair mean above 2.5 V + this = crossing magnet seen
    // 4S battery, averaged over battery_avg_s so a servo's start does not count: below low the robot finishes the job it
    // is on, parks and refuses new jobs (the BMS would otherwise cut the power mid-swivel, at about 12 V)
    double battery_low_v = 13.2, battery_ok_v = 14.0, battery_avg_s = 3.0;
    double step_timeout_s = 20.0;                           // any single motion step
    // power-up: no servo pulses for this long, so the 6 V rail (XL4015 switch-on overshoot, simulated 6.2-6.8 V) settles
    // before a servo moves; the controller also starts with the servos limp and the motors stopped
    double startup_hold_s = 1.0;
};

}  // namespace rl::control
