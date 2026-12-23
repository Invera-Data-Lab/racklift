// sim::Rig + sim::RobotParams - the data the sim runs on, loaded from JSON.
//
//   Rig          sim/build/rig/robot_rig.json (cad/export_rig.py): every part's light mesh, moving group, colour and
//                estimated mass, plus the rack geometry and the viewer frames (pod -> hub matrix, pivots).
//   RobotParams  sim3d/config/robot.json: motor / servo / stepper specs, payload, deadbolt tolerance.
//   make_control_config() turns both into the controller's control::Config, so the controller and the physics agree.
#pragma once
#include <array>
#include <string>
#include <vector>

#include "control/config.hpp"

#include "sim/power.hpp"

namespace rl::sim {

struct Part {
    std::string key, group, mesh, mesh_light;   // full-detail GLB (default) / light GLB (--light)
    std::string material;                       // petg / steel / aluminium / delrin / bought (mass estimate)
    std::string label;                          // parts-tree row in the robot view (hover name), e.g. "P02 motor cap"
    float metalness = 0.0f, roughness = 0.42f;  // from the web robot view's material (same look)
    unsigned char rgba[4]{154, 165, 180, 255};
    double mass_kg = 0;
    double pivot_x = 0, pivot_y = 0;   // fork pinions: own rotation centre (robot frame, mm)
};

struct Rig {
    double bay_pitch = 0, rail_z_lower = 0, rail_z_upper = 0, climb_max = 0, fork_reach = 0, pick_lift = 0;
    double climb_pinion_r = 0, swivel_ratio = 2, fork_mid_ratio = 0.5, fork_pinion_r = 8;
    int bays = 2;
    std::vector<double> shelves_z;
    std::array<float, 16> pod_to_hub{};          // row-major 4x4
    std::array<double, 3> servo_pivot{}, climb_pivot{};
    bool lower_leg_mirrored = true;
    double robot_kg = 0, leg_kg = 0, fork_moving_kg = 0;
    std::vector<Part> parts;
};

struct RobotParams {
    // drive
    int drive_count = 2;
    double drive_rpm = 100, drive_rated_nm = 0.25, drive_stall_nm = 0.8, rack_eff = 0.85, rolling_drag_n = 3;
    bool self_locking = true;
    // drive motor driver (L298N): voltage lost in the bridge = drop_v0 + drop_ohm x I
    std::string driver_part = "L298N";
    double drv_v0 = 1.7, drv_ohm = 1.1, drv_cont_a = 2.0, drv_peak_a = 3.0;
    double motor_v_max = 12.0;              // the leg board caps the motor at this (PWM scaled to the live supply)
    // swivel
    double servo_nm = 2.45, servo_s_per_60 = 0.16, swivel_ratio = 2, pod_drag_nm = 0.15;
    // fork
    double stepper_nm = 0.4, stepper_usable = 0.5, lead_mm = 8, screw_eff = 0.35, fork_drag_n = 5, fork_speed = 120, fork_accel = 600;
    int steps_per_rev = 200, microsteps = 8;
    double stage_ratio = 2;
    // devices (REALISTIC model)
    double worm_eff = 0.5, motor_ratio = 90, encoder_ppr = 11, rotor_j = 6e-8, servo_deadband = 0.2, stepper_half_rps = 8;
    double h2_k = 1.04, h2_r = 0.97, h2_pitch = 1.0008, h2_servo = 0.96, h1_hall_off = 0.2, h2_hall_off = -0.25;
    double lc_rate = 10, lc_noise = 0.6, lc_counts_per_g = 105;
    double hall_peak_v = 1.5, hall_sigma_mm = 6.0, hall_spacing_mm = 8.0, hall_noise_v = 0.005;   // P08 49E pair
    double switch_window_deg = 3.0, switch_hyst_deg = 0.5;                                       // P09 A3144
    double motor_rth = 20.0, motor_cth = 15.0, ambient_c = 25.0;                                  // motor can thermal
    double supply_v = 12.2, supply_sag_v_a = 0.15;
    double servo_us0 = 600.0, servo_us_per_deg = 20.0;          // pulse width for pod 0 deg, us per pod deg (horn fitted true)
    // assembly spread (--assembly-seed): the largest random error of each kind, see sim/sim_hal.hpp Assembly
    double spread_horn_deg = 4.0, spread_hall_mm = 1.5, spread_magnet_mm = 0.2, spread_hall_zero_v = 0.08;
    double spread_pinion = 0.004, spread_fork = 0.01, spread_lc_offset_g = 300.0, spread_lc_gain = 0.1, spread_reversed = 0.5;
    double sw_trip = 0.5, sw_hyst = 0.15, sw_bounce_s = 0.003;
    PowerParams power;                      // battery, converters, servo current, chip heat (racklift_sim --power)
    // misc
    double payload_kg = 0.5, deadbolt_tol_mm = 1.0, hall_window_mm = 1.5, wheel_span_mm = 240.33;
    int physics_hz = 500;
};

Rig load_rig(const std::string& path);                 // throws std::runtime_error with a hint if missing
RobotParams load_params(const std::string& path);
control::Config make_control_config(const Rig& rig, const RobotParams& p);

}  // namespace rl::sim
