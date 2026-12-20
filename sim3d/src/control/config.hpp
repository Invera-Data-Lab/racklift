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
    double move_time(double pod_deg) const { return std::abs(pod_deg) / 60.0 * servo_s_per_60deg * gear_ratio + settle_s; }
};

struct ForkConfig {
    double steps_per_rev = 200 * 8;                         // 1.8 deg stepper, 1/8 microstep
    double lead_mm = 8.0;                                   // T8 lead screw (CNC4759-A): ESTIMATE, check 2 / 8 mm
    double stage_ratio = 2.0;                               // tines move 2x the nut (1:2 rack-pinion)
    double max_speed = 120.0;                               // mm/s at the tines
    double steps_per_mm() const { return steps_per_rev / (lead_mm * stage_ratio); }
};

struct Config {
    RackGeometry rack;
    DriveConfig drive;
    SwivelConfig swivel;
    ForkConfig fork;
    double load_present_g = 50.0;                           // load cell above this = carrying a load
    double debounce_s = 0.010;                              // switches and Hall inputs must be stable this long
    double step_timeout_s = 20.0;                           // any single motion step
};

}  // namespace rl::control
