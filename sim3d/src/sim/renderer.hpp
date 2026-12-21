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
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

#include <raylib.h>
#include <raymath.h>

#include "sim/rig.hpp"

namespace rl::sim {

struct PickHit {                                          // the part under the mouse
    std::string label;          // parts-tree name, e.g. "P01 carriage pod + 40T + arm"
    std::string where;          // instance: "H1 upper leg", "Bay 1 lower crossing", "" for single parts
    std::string key;            // rig part key
    float distance = 0;         // m from the camera
};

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
    // per frame: prepare(); begin(); draw(); [grid / rulers]; end()  - end() scales the 3D image to the screen
    void begin(const Camera3D& cam, Color background);
    void draw(const SceneState& s, const Camera3D& cam);   // opaque parts, then see-through parts far to near
    void end();
    // the nearest drawn, opaque part under a screen point (after prepare()); false if none. Ray-tests each candidate's
    // bounding box first, then its triangles: call it only when the mouse moved
    bool pick(const Camera3D& cam, Vector2 screen, PickHit& out, bool ghost_rack) const;
    std::string highlight_key, highlight_where;            // this part instance is drawn slightly lighter (hover)
    void set_light(bool light);                            // switch FULL / LIGHT detail while running
    bool light() const { return light_; }
    float render_scale = 1.0f;                             // 3D resolution vs the screen's (0.5 = half: much faster)
    std::set<std::string> hidden;                         // part keys not drawn (--hide, for checking views)
    int part_count() const { return static_cast<int>(rig_.parts.size()); }

private:
    struct Draw { const Part* part; Matrix m; const char* where = ""; };
    void collect(const SceneState& s, std::vector<Draw>& out) const;
    void draw_part(const Part& p, const Matrix& m, bool ghost, bool lit = false);
    void ensure_target(int w, int h);
    void load_models();
    std::string build_dir_;
    void free_target();

    const Rig& rig_;
    bool light_ = false;
    const std::string& mesh_of(const Part& p) const { return light_ ? p.mesh_light : p.mesh; }
    std::unordered_map<std::string, Model> models_;
    std::unordered_map<std::string, Vector3> centres_;   // mesh bounding-box centre, mm (part frame)
    Shader shader_{};
    unsigned int fbo_ = 0, color_tex_ = 0, depth_tex_ = 0;     // off-screen 3D target (render_scale, 24-bit depth)
    int tw_ = 0, th_ = 0;
    int metal_loc_ = -1, rough_loc_ = -1;
    std::vector<Draw> list_;
};

}  // namespace rl::sim
