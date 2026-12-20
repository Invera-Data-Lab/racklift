#include "sim/ruler.hpp"

#include <cmath>

#include <raymath.h>

namespace rl::sim {

namespace {
constexpr Color XC{239, 68, 68, 255}, YC{34, 197, 94, 255}, ZC{59, 130, 246, 255};
Vector3 m(Vector3 mm) { return Vector3Scale(mm, 0.001f); }   // the scene is drawn in metres
}  // namespace

Ruler Ruler::for_rack(const Rig& rig) {
    Ruler r;
    r.origin_mm = {0, 0, 0};                                            // rack origin: bay 0 centre, floor of the rails
    r.x0 = -100.0f;
    r.x1 = float(std::ceil((rig.bay_pitch * (rig.bays - 1) + 300.0) / 100.0) * 100.0);
    r.y0 = -100.0f;
    r.y1 = float(std::ceil((rig.fork_reach + 160.0) / 100.0) * 100.0);
    r.z0 = 0.0f;
    r.z1 = float(std::ceil((rig.rail_z_upper + rig.climb_max + 150.0) / 100.0) * 100.0);
    return r;
}

void Ruler::draw_3d() const {
    const Vector3 o = origin_mm;
    DrawLine3D(m({o.x + x0, o.y, o.z}), m({o.x + x1, o.y, o.z}), XC);
    DrawLine3D(m({o.x, o.y + y0, o.z}), m({o.x, o.y + y1, o.z}), YC);
    DrawLine3D(m({o.x, o.y, o.z + z0}), m({o.x, o.y, o.z + z1}), ZC);
    auto ticks = [&](float a0, float a1, auto at, auto dir, Color c) {
        for (float t = std::ceil(a0 / minor) * minor; t <= a1 + 0.01f; t += minor) {
            const bool big = std::fmod(std::fabs(t) + 0.01f, major) < 0.1f;
            const float len = big ? 18.0f : 6.0f;
            const Vector3 p = at(t);
            DrawLine3D(m(p), m(Vector3Add(p, Vector3Scale(dir, len))), big ? c : Fade(c, 0.6f));
        }
    };
    ticks(x0, x1, [&](float t) { return Vector3{o.x + t, o.y, o.z}; }, Vector3{0, 0, 1}, XC);   // X ticks point up
    ticks(y0, y1, [&](float t) { return Vector3{o.x, o.y + t, o.z}; }, Vector3{0, 0, 1}, YC);   // Y ticks point up
    ticks(z0, z1, [&](float t) { return Vector3{o.x, o.y, o.z + t}; }, Vector3{-1, 0, 0}, ZC);  // Z ticks point to -x
}

void Ruler::draw_labels(const Camera3D& cam, const Font& font, bool cm) const {
    const Vector3 fwd = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    auto label = [&](Vector3 mm, const char* txt, Color c, float size) {
        const Vector3 w = m(mm);
        if (Vector3DotProduct(Vector3Subtract(w, cam.position), fwd) <= 0.0f) return;   // behind the camera
        const Vector2 s = GetWorldToScreen(w, cam);
        DrawTextEx(font, txt, {s.x + 4, s.y - size - 2}, size, 0.0f, c);
    };
    const Vector3 o = origin_mm;
    auto num = [&](float t) { return cm ? TextFormat("%.0f", t / 10.0f) : TextFormat("%.0f", t); };
    for (float t = std::ceil(x0 / major) * major; t <= x1 + 0.01f; t += major)
        if (std::fabs(t) > 0.01f) label({o.x + t, o.y, o.z + 18}, num(t), XC, 12);
    for (float t = std::ceil(y0 / major) * major; t <= y1 + 0.01f; t += major)
        if (std::fabs(t) > 0.01f) label({o.x, o.y + t, o.z + 18}, num(t), YC, 12);
    for (float t = std::ceil(z0 / major) * major; t <= z1 + 0.01f; t += major)
        if (std::fabs(t) > 0.01f) label({o.x - 22, o.y, o.z + t}, num(t), ZC, 12);
    const char* unit = cm ? "cm" : "mm";
    label({o.x + x1 + 20, o.y, o.z}, TextFormat("X %s", unit), XC, 15);
    label({o.x, o.y + y1 + 20, o.z}, TextFormat("Y %s", unit), YC, 15);
    label({o.x, o.y, o.z + z1 + 20}, TextFormat("Z %s", unit), ZC, 15);
    label({o.x, o.y, o.z}, "0", Color{203, 213, 225, 255}, 12);
}

}  // namespace rl::sim
