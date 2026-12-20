#include "sim/renderer.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>

#include <raymath.h>
#include <rlgl.h>

namespace rl::sim {

namespace {

const char* VS = R"(#version 330
in vec3 vertexPosition;
in vec3 vertexNormal;
uniform mat4 mvp;
uniform mat4 matNormal;
out vec3 fragNormal;
void main() {
    fragNormal = normalize(vec3(matNormal * vec4(vertexNormal, 0.0)));
    gl_Position = mvp * vec4(vertexPosition, 1.0);
})";

const char* FS = R"(#version 330
in vec3 fragNormal;
uniform vec4 colDiffuse;
uniform vec3 lightDir;
out vec4 finalColor;
void main() {
    vec3 n = normalize(fragNormal);
    float key = max(dot(n, -lightDir), 0.0);
    float sky = 0.5 + 0.5 * n.z;                 // hemisphere fill, z up
    vec3 c = colDiffuse.rgb * (0.28 + 0.30 * sky + 0.62 * key);
    finalColor = vec4(c, colDiffuse.a);
})";

// row-major 4x4 numbers -> raylib Matrix (its fields are listed row by row: m0 m4 m8 m12 / m1 m5 ...)
Matrix from_rows(const std::array<float, 16>& r) {
    return Matrix{r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11], r[12], r[13], r[14], r[15]};
}
// parent . local (column-vector maths); raylib's MatrixMultiply(a, b) applies a first, then b
Matrix mul(const Matrix& parent, const Matrix& local) { return MatrixMultiply(local, parent); }
Matrix T(double x, double y, double z) { return MatrixTranslate(float(x), float(y), float(z)); }
Matrix Rz(double deg) { return MatrixRotateZ(float(deg * DEG2RAD)); }

bool in(const std::string& g, const char* name) { return g == name; }

}  // namespace

Renderer::Renderer(const Rig& rig, const std::string& build_dir, bool light) : rig_(rig), light_(light) {
    shader_ = LoadShaderFromMemory(VS, FS);
    shader_.locs[SHADER_LOC_MATRIX_NORMAL] = GetShaderLocation(shader_, "matNormal");
    light_loc_ = GetShaderLocation(shader_, "lightDir");
    const Vector3 light_dir = Vector3Normalize({-0.35f, 0.55f, -0.75f});
    SetShaderValue(shader_, light_loc_, &light_dir, SHADER_UNIFORM_VEC3);
    for (const Part& p : rig.parts) {
        const std::string& mesh = mesh_of(p);
        if (models_.count(mesh)) continue;
        const std::string path = build_dir + "/" + mesh;
        Model m = LoadModel(path.c_str());
        if (m.meshCount == 0) { std::fprintf(stderr, "renderer: could not load %s\n", path.c_str()); continue; }
        for (int i = 0; i < m.materialCount; ++i) m.materials[i].shader = shader_;
        const BoundingBox bb = GetModelBoundingBox(m);
        centres_[mesh] = Vector3Scale(Vector3Add(bb.min, bb.max), 0.5f);
        models_[mesh] = m;
    }
}

Renderer::~Renderer() {
    for (auto& [_, m] : models_) {
        for (int i = 0; i < m.materialCount; ++i) m.materials[i].shader = Shader{rlGetShaderIdDefault(), rlGetShaderLocsDefault()};
        UnloadModel(m);
    }
    UnloadShader(shader_);
}

void Renderer::collect(const SceneState& s, std::vector<Draw>& out) const {
    const Matrix P2H = from_rows(rig_.pod_to_hub);
    const Matrix robot = T(s.x, 0, s.z);
    const double rail_z[2] = {rig_.rail_z_lower, rig_.rail_z_upper};
    const double climb_ang = (s.z + s.x) / rig_.climb_pinion_r;                      // rad, pinion rolling on the rack
    for (const Part& p : rig_.parts) {
        const std::string& g = p.group;
        if (in(g, "world")) {
            out.push_back({&p, MatrixIdentity()});
        } else if (g.rfind("crossing.", 0) == 0) {
            for (int b = 0; b < rig_.bays; ++b) {
                const bool locked = b < int(s.crossing_locked.size()) ? s.crossing_locked[b] : true;
                if ((in(g, "crossing.locked") && !locked) || (in(g, "crossing.unlocked") && locked)) continue;
                for (double rz : rail_z)
                    out.push_back({&p, mul(mul(T(rig_.bay_pitch * b, 0, rz), P2H), Rz(s.crossing_deg[b]))});
            }
        } else if (in(g, "robot")) {
            out.push_back({&p, robot});
        } else if (in(g, "fork.mid")) {
            out.push_back({&p, mul(robot, T(0, rig_.fork_mid_ratio * s.fork, 0))});
        } else if (in(g, "fork.tines")) {
            out.push_back({&p, mul(robot, T(0, s.fork, 0))});
        } else if (in(g, "fork.pinion")) {
            const double ang = (p.key.find("left") != std::string::npos ? -1.0 : 1.0) * (rig_.fork_mid_ratio * s.fork / rig_.fork_pinion_r) * RAD2DEG;
            const Matrix spin = mul(mul(T(p.pivot_x, p.pivot_y, 0), Rz(ang)), T(-p.pivot_x, -p.pivot_y, 0));
            out.push_back({&p, mul(mul(robot, T(0, rig_.fork_mid_ratio * s.fork, 0)), spin)});
        } else if (g.rfind("leg.", 0) == 0) {
            for (int leg = 0; leg < 2; ++leg) {                                      // 0 = H2 lower (mirrored), 1 = H1 upper
                const bool mirrored = leg == 0 && rig_.lower_leg_mirrored;
                Matrix hub = mul(robot, T(0, 0, rail_z[leg]));
                if (mirrored) hub = mul(hub, MatrixRotateY(PI));
                hub = mul(hub, P2H);
                const Matrix carriage = mul(hub, Rz(s.swivel));
                Matrix m = hub;
                if (in(g, "leg.servo")) m = mul(mul(hub, T(rig_.servo_pivot[0], rig_.servo_pivot[1], rig_.servo_pivot[2])), Rz(-rig_.swivel_ratio * s.swivel));
                else if (in(g, "leg.carriage")) m = (p.key == "cp_pod_cam" && mirrored) ? mul(carriage, Rz(180)) : carriage;
                else if (in(g, "leg.climb")) m = mul(mul(carriage, T(rig_.climb_pivot[0], rig_.climb_pivot[1], rig_.climb_pivot[2])),
                                                    MatrixRotateY(float(leg == 1 ? -climb_ang : climb_ang)));
                out.push_back({&p, m});
            }
        } else if (in(g, "load")) {
            out.push_back({&p, T(s.load_x, s.load_y, s.load_z)});
        }
    }
}

void Renderer::draw_part(const Part& p, const Matrix& m, bool ghost) {
    auto it = models_.find(mesh_of(p));
    if (it == models_.end()) return;
    Model& model = it->second;
    Color c{p.rgba[0], p.rgba[1], p.rgba[2], ghost ? static_cast<unsigned char>(std::min<int>(p.rgba[3], 60)) : p.rgba[3]};
    const Matrix world = mul(MatrixScale(0.001f, 0.001f, 0.001f), m);                // mm -> m
    for (int i = 0; i < model.meshCount; ++i) {
        Material& mat = model.materials[model.meshMaterial[i]];
        mat.maps[MATERIAL_MAP_DIFFUSE].color = c;
        DrawMesh(model.meshes[i], mat, world);
    }
}

void Renderer::draw(const SceneState& s, Vector3 camera_m) {
    std::vector<Draw> list;
    list.reserve(rig_.parts.size() * 4);
    collect(s, list);
    std::vector<Draw> clear;
    for (const Draw& d : list) {
        const bool ghost = s.ghost_rack && d.part->key == "rack_bays";
        if (d.part->rgba[3] < 255 || ghost) { clear.push_back(d); continue; }
        draw_part(*d.part, d.m, false);
    }
    // see-through parts last, farthest first: blending only looks right when each one is laid over what is behind it
    const Vector3 cam_mm = Vector3Scale(camera_m, 1000.0f);
    auto dist = [&](const Draw& d) {
        auto c = centres_.find(mesh_of(*d.part));
        const Vector3 local = c == centres_.end() ? Vector3{0, 0, 0} : c->second;
        return Vector3DistanceSqr(Vector3Transform(local, d.m), cam_mm);
    };
    std::sort(clear.begin(), clear.end(), [&](const Draw& a, const Draw& b) { return dist(a) > dist(b); });
    rlDisableDepthMask();
    for (const Draw& d : clear) draw_part(*d.part, d.m, s.ghost_rack && d.part->key == "rack_bays");
    rlEnableDepthMask();
}

}  // namespace rl::sim
