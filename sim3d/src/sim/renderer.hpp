// sim::Renderer - draws the robot and the rack with raylib from robot_rig.json + the light GLBs.
//
// The transform chain is the robot view's (sim/view_robot.py), in the rack frame (mm, z up), scaled to metres for
// drawing:
//   world parts            identity
//   crossing b, level l    T(bay_x(b), 0, rail_z(l)) . pod_to_hub . Rz(crossing angle)
//   robot parts            T(x, 0, z)
//   leg (H1 upper, H2 lower, mirrored = Ry(180))   robot . T(0, 0, rail_z) . [Ry(180)] . pod_to_hub, then
//     fixed: .   servo: . T(servo_pivot) . Rz(-ratio * swivel)   carriage: . Rz(swivel)   climb: carriage . T(climb_pivot) . Ry(+-s/r)
//   fork mid / pinions / tines   robot . T(0, ratio * fork, 0) [. pinion spin about its centre] / robot . T(0, fork, 0)
//   load                   T(load pose)
#pragma once
#include <string>
#include <unordered_map>
#include <vector>

#include <raylib.h>
#include <raymath.h>

#include "sim/rig.hpp"

namespace rl::sim {

struct SceneState {
    double x = 0, z = 0, swivel = 0, fork = 0;
    std::vector<double> crossing_deg;
    std::vector<bool> crossing_locked;
    double load_x = 0, load_y = 0, load_z = 0;
    bool ghost_rack = true;
};

class Renderer {
public:
    // needs an open raylib window; light = draw the light GLBs instead of the full-detail ones
    Renderer(const Rig& rig, const std::string& build_dir, bool light = false);
    ~Renderer();
    void prepare(const SceneState& s);                    // each frame, before BeginMode3D: places every part instance
    void draw(const SceneState& s, Vector3 camera_m);   // inside BeginMode3D; camera in metres (see-through parts are sorted by it)
    int part_count() const { return static_cast<int>(rig_.parts.size()); }

private:
    struct Draw { const Part* part; Matrix m; };
    void collect(const SceneState& s, std::vector<Draw>& out) const;
    void draw_part(const Part& p, const Matrix& m, bool ghost);

    const Rig& rig_;
    bool light_ = false;
    const std::string& mesh_of(const Part& p) const { return light_ ? p.mesh_light : p.mesh; }
    std::unordered_map<std::string, Model> models_;
    std::unordered_map<std::string, Vector3> centres_;   // mesh bounding-box centre, mm (part frame)
    Shader shader_{};
    int light_loc_ = -1, metal_loc_ = -1, rough_loc_ = -1, kind_loc_ = -1, axis_loc_ = -1;
    std::unordered_map<std::string, int> brush_axis_;     // longest dimension of each mesh (aluminium brushing)
    std::vector<Draw> list_;
    void draw_grid() const;
};

}  // namespace rl::sim
