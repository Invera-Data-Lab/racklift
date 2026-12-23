#include "sim/rig.hpp"

#include <cstdio>
#include <fstream>
#include <stdexcept>

#include <nlohmann/json.hpp>

namespace rl::sim {

using nlohmann::json;

namespace {
json read_json(const std::string& path, const char* hint) {
    std::ifstream f(path);
    if (!f) throw std::runtime_error("cannot open " + path + " - " + hint);
    return json::parse(f);
}
void hex_rgba(const std::string& hex, double opacity, unsigned char out[4]) {
    unsigned r = 154, g = 165, b = 180;
    if (hex.size() == 7) std::sscanf(hex.c_str() + 1, "%02x%02x%02x", &r, &g, &b);
    out[0] = r; out[1] = g; out[2] = b; out[3] = static_cast<unsigned char>(opacity * 255.0 + 0.5);
}
}  // namespace

Rig load_rig(const std::string& path) {
    json j = read_json(path, "run: pixi run build-forklift && pixi run build-crossing && pixi run light-models && pixi run rig");
    const json& c = j.at("constants");
    Rig r;
    r.bay_pitch = c.at("bay_pitch");
    r.bays = c.at("bays");
    r.rail_z_lower = c.at("rail_z_lower");
    r.rail_z_upper = c.at("rail_z_upper");
    r.shelves_z = c.at("shelves_z").get<std::vector<double>>();
    r.climb_max = c.at("climb_max");
    r.fork_reach = c.at("fork_reach");
    r.pick_lift = c.at("pick_lift");
    r.climb_pinion_r = c.at("climb_pinion_r");
    r.swivel_ratio = c.at("swivel_gear_ratio");
    r.fork_mid_ratio = c.at("fork_mid_ratio");
    r.fork_pinion_r = c.at("fork_pinion_r");
    r.lower_leg_mirrored = c.at("lower_leg_mirrored");
    auto m = c.at("pod_to_hub");
    for (int i = 0; i < 4; ++i)
        for (int k = 0; k < 4; ++k) r.pod_to_hub[i * 4 + k] = m.at(i).at(k).get<float>();
    for (int i = 0; i < 3; ++i) {
        r.servo_pivot[i] = c.at("servo_pivot_mm").at(i);
        r.climb_pivot[i] = c.at("climb_pivot_mm").at(i);
    }
    r.robot_kg = j.at("mass").at("robot_total_kg");
    r.leg_kg = j.at("mass").at("leg_kg");
    r.fork_moving_kg = j.at("mass").at("fork_moving_kg");
    for (const json& p : j.at("parts")) {
        Part part;
        part.key = p.at("key");
        part.group = p.at("group");
        part.mesh = p.at("mesh");
        part.mesh_light = p.value("mesh_light", part.mesh);
        part.material = p.value("material", "petg");
        part.label = p.value("label", part.key);
        part.metalness = p.value("metalness", 0.0f);
        part.roughness = p.value("roughness", 0.42f);
        part.mass_kg = p.at("mass_kg");
        hex_rgba(p.value("color", "#9aa5b4"), p.value("opacity", 1.0), part.rgba);
        if (p.contains("pivot_mm")) { part.pivot_x = p["pivot_mm"][0]; part.pivot_y = p["pivot_mm"][1]; }
        r.parts.push_back(part);
    }
    return r;
}

RobotParams load_params(const std::string& path) {
    json j = read_json(path, "the sim's parameter file (sim3d/config/robot.json)");
    RobotParams p;
    const json& d = j.at("drive_motor");
    p.drive_count = d.value("count", p.drive_count);
    p.drive_rpm = d.value("no_load_rpm", p.drive_rpm);
    p.drive_rated_nm = d.value("rated_torque_nm", p.drive_rated_nm);
    p.drive_stall_nm = d.value("stall_torque_nm", p.drive_stall_nm);
    p.rack_eff = d.value("rack_efficiency", p.rack_eff);
    p.self_locking = d.value("self_locking", p.self_locking);
    p.rolling_drag_n = d.value("rolling_drag_n", p.rolling_drag_n);
    if (j.contains("drive_driver")) {
        const json& dd = j["drive_driver"];
        p.driver_part = dd.value("part", p.driver_part).substr(0, dd.value("part", p.driver_part).find(' '));
        p.drv_v0 = dd.value("drop_v0", p.drv_v0);
        p.drv_ohm = dd.value("drop_ohm", p.drv_ohm);
        p.drv_cont_a = dd.value("continuous_a", p.drv_cont_a);
        p.drv_peak_a = dd.value("peak_a", p.drv_peak_a);
        p.motor_v_max = dd.value("motor_v_max", p.motor_v_max);
    }
    const json& s = j.at("swivel_servo");
    p.servo_nm = s.value("torque_nm", p.servo_nm);
    p.servo_s_per_60 = s.value("s_per_60deg", p.servo_s_per_60);
    p.swivel_ratio = s.value("gear_ratio", p.swivel_ratio);
    p.pod_drag_nm = s.value("pod_drag_nm", p.pod_drag_nm);
    const json& f = j.at("fork_stepper");
    p.stepper_nm = f.value("holding_torque_nm", p.stepper_nm);
    p.stepper_usable = f.value("usable_torque_fraction", p.stepper_usable);
    p.lead_mm = f.value("lead_mm", p.lead_mm);
    p.screw_eff = f.value("screw_efficiency", p.screw_eff);
    p.steps_per_rev = f.value("steps_per_rev", p.steps_per_rev);
    p.microsteps = f.value("microsteps", p.microsteps);
    p.stage_ratio = f.value("stage_ratio", p.stage_ratio);
    p.fork_speed = f.value("max_speed_mm_s", p.fork_speed);
    p.fork_drag_n = f.value("drag_n", p.fork_drag_n);
    p.fork_accel = f.value("accel_mm_s2", p.fork_accel);
    if (j.contains("devices")) {
        const json& d2 = j["devices"];
        p.worm_eff = d2.value("worm_efficiency", p.worm_eff);
        p.motor_ratio = d2.value("motor_gear_ratio", p.motor_ratio);
        p.encoder_ppr = d2.value("encoder_ppr", p.encoder_ppr);
        p.rotor_j = d2.value("rotor_inertia_kgm2", p.rotor_j);
        p.servo_deadband = d2.value("servo_deadband_deg", p.servo_deadband);
        p.stepper_half_rps = d2.value("stepper_half_torque_rps", p.stepper_half_rps);
        if (d2.contains("h2_vs_h1")) {
            const json& h = d2["h2_vs_h1"];
            p.h2_k = h.value("k", p.h2_k); p.h2_r = h.value("r", p.h2_r); p.h2_pitch = h.value("pinion_pitch", p.h2_pitch);
            p.h2_servo = h.value("servo_speed", p.h2_servo); p.h2_hall_off = h.value("hall_offset_mm", p.h2_hall_off);
        }
        if (d2.contains("load_cell")) {
            const json& l = d2["load_cell"];
            p.lc_rate = l.value("rate_hz", p.lc_rate); p.lc_noise = l.value("noise_g", p.lc_noise); p.lc_counts_per_g = l.value("counts_per_g", p.lc_counts_per_g);
        }
        if (d2.contains("crossing_sensor")) {
            const json& h = d2["crossing_sensor"];
            p.hall_peak_v = h.value("peak_v", p.hall_peak_v); p.hall_sigma_mm = h.value("sigma_mm", p.hall_sigma_mm);
            p.hall_spacing_mm = h.value("spacing_mm", p.hall_spacing_mm); p.hall_noise_v = h.value("noise_v", p.hall_noise_v);
            p.h1_hall_off = h.value("h1_offset_mm", p.h1_hall_off);
        }
        if (d2.contains("swivel_switch")) {
            p.switch_window_deg = d2["swivel_switch"].value("window_deg", p.switch_window_deg);
            p.switch_hyst_deg = d2["swivel_switch"].value("hysteresis_deg", p.switch_hyst_deg);
        }
        if (d2.contains("motor_thermal")) {
            const json& m = d2["motor_thermal"];
            p.motor_rth = m.value("rth_k_per_w", p.motor_rth); p.motor_cth = m.value("cth_j_per_k", p.motor_cth); p.ambient_c = m.value("ambient_c", p.ambient_c);
        }
        if (d2.contains("supply")) { p.supply_v = d2["supply"].value("nominal_v", p.supply_v); p.supply_sag_v_a = d2["supply"].value("sag_v_per_a", p.supply_sag_v_a); }
        if (d2.contains("servo_pulse")) {
            p.servo_us0 = d2["servo_pulse"].value("us_at_0deg", p.servo_us0);
            p.servo_us_per_deg = d2["servo_pulse"].value("us_per_pod_deg", p.servo_us_per_deg);
        }
        if (d2.contains("limit_switch")) {
            const json& w = d2["limit_switch"];
            p.sw_trip = w.value("trip_mm", p.sw_trip); p.sw_hyst = w.value("hysteresis_mm", p.sw_hyst); p.sw_bounce_s = w.value("bounce_ms", 3.0) / 1000.0;
        }
    }
    if (j.contains("assembly_spread")) {
        const json& a = j["assembly_spread"];
        p.spread_horn_deg = a.value("servo_horn_deg", p.spread_horn_deg);
        p.spread_hall_mm = a.value("hall_sensor_mm", p.spread_hall_mm);
        p.spread_magnet_mm = a.value("magnet_mm", p.spread_magnet_mm);
        p.spread_hall_zero_v = a.value("hall_zero_v", p.spread_hall_zero_v);
        p.spread_pinion = a.value("pinion_scale", p.spread_pinion);
        p.spread_fork = a.value("fork_scale", p.spread_fork);
        p.spread_lc_offset_g = a.value("load_cell_offset_g", p.spread_lc_offset_g);
        p.spread_lc_gain = a.value("load_cell_gain", p.spread_lc_gain);
        p.spread_reversed = a.value("wiring_reversed_chance", p.spread_reversed);
    }
    if (j.contains("power")) {
        const json& w = j["power"];
        PowerParams& q = p.power;
        q.cells = w.value("cells", q.cells);
        q.parallel = w.value("parallel", q.parallel);
        q.cell_ah = w.value("cell_ah", q.cell_ah);
        q.cell_r = w.value("cell_ohm", q.cell_r);
        q.wire_r = w.value("wire_ohm", q.wire_r);
        q.polar_r = w.value("cell_slow_ohm", q.polar_r);
        q.start_soc = w.value("start_charge", q.start_soc);
        q.cutoff_v = w.value("bms_cutoff_v", q.cutoff_v);
        q.drv_v0 = w.value("driver_v0", q.drv_v0);
        q.drv_ohm = w.value("driver_ohm", q.drv_ohm);
        q.drv_limit_a = w.value("driver_limit_a", q.drv_limit_a);
        q.motor_path_ohm = w.value("motor_path_ohm", q.motor_path_ohm);
        q.v6_set = w.value("v6_set", q.v6_set);
        q.v6_limit_a = w.value("v6_limit_a", q.v6_limit_a);
        q.v6_cap_f = w.value("v6_cap_f", q.v6_cap_f);
        q.servo_path_ohm = w.value("servo_path_ohm", q.servo_path_ohm);
        q.servo_idle_a = w.value("servo_idle_a", q.servo_idle_a);
        q.servo_run_a = w.value("servo_run_a", q.servo_run_a);
        q.servo_stall_a = w.value("servo_stall_a", q.servo_stall_a);
        q.stepper_run_a = w.value("stepper_run_a", q.stepper_run_a);
        q.stepper_hold_a = w.value("stepper_hold_a", q.stepper_hold_a);
        q.stepper_ohm = w.value("stepper_ohm", q.stepper_ohm);
        q.logic_a = w.value("logic_a", q.logic_a);
        q.radio_a = w.value("radio_a", q.radio_a);
        q.sensors_a = w.value("sensors_a", q.sensors_a);
        q.ambient_c = w.value("ambient_c", q.ambient_c);
    }
    p.payload_kg = j.value("payload_kg", p.payload_kg);
    p.deadbolt_tol_mm = j.value("deadbolt_tolerance_mm", p.deadbolt_tol_mm);
    p.hall_window_mm = j.value("hall_window_mm", p.hall_window_mm);
    p.wheel_span_mm = j.value("leg_wheel_span_mm", p.wheel_span_mm);
    p.physics_hz = j.value("physics_hz", p.physics_hz);
    return p;
}

control::Config make_control_config(const Rig& rig, const RobotParams& p) {
    control::Config c;
    c.rack.bay_pitch = rig.bay_pitch;
    c.rack.bays = rig.bays;
    for (size_t i = 0; i < c.rack.shelves_z.size() && i < rig.shelves_z.size(); ++i) c.rack.shelves_z[i] = rig.shelves_z[i];
    c.rack.climb_max = rig.climb_max;
    c.rack.fork_reach = rig.fork_reach;
    c.rack.pick_lift = rig.pick_lift;
    c.drive.pinion_r = rig.climb_pinion_r;
    c.drive.max_speed = std::min(c.drive.max_speed, 0.85 * p.drive_rpm / 60.0 * 2.0 * M_PI * rig.climb_pinion_r);
    c.swivel.servo_s_per_60deg = p.servo_s_per_60;
    c.swivel.gear_ratio = p.swivel_ratio;
    c.fork.steps_per_rev = p.steps_per_rev * p.microsteps;
    c.fork.lead_mm = p.lead_mm;
    c.fork.stage_ratio = p.stage_ratio;
    c.fork.max_speed = p.fork_speed;
    c.load_present_g = std::max(20.0, 0.3 * p.payload_kg * 1000.0);
    c.cal_ref_load_g = p.payload_kg * 1000.0;               // the sim's load is the calibration reference
    c.servo_us_per_pod_deg = p.servo_us_per_deg;
    c.servo_us_at_0 = p.servo_us0;
    return c;
}

}  // namespace rl::sim
