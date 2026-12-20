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

namespace rl::sim {

struct Part {
    std::string key, group, mesh, mesh_light;   // full-detail GLB (default) / light GLB (--light)
    std::string material;                       // petg / steel / aluminium / delrin / bought (sets the surface texture)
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
    // swivel
    double servo_nm = 2.45, servo_s_per_60 = 0.16, swivel_ratio = 2, pod_drag_nm = 0.15;
    // fork
    double stepper_nm = 0.4, stepper_usable = 0.5, lead_mm = 8, screw_eff = 0.35, fork_drag_n = 5, fork_speed = 120, fork_accel = 600;
    int steps_per_rev = 200, microsteps = 8;
    double stage_ratio = 2;
    // misc
    double payload_kg = 0.5, deadbolt_tol_mm = 1.0, hall_window_mm = 1.5, wheel_span_mm = 240.33;
    int physics_hz = 500;
};

Rig load_rig(const std::string& path);                 // throws std::runtime_error with a hint if missing
RobotParams load_params(const std::string& path);
control::Config make_control_config(const Rig& rig, const RobotParams& p);

}  // namespace rl::sim
