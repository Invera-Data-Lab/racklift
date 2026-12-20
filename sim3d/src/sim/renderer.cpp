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
uniform mat4 matModel;
uniform mat4 matNormal;
out vec3 fragPos;
out vec3 fragNormal;
out vec3 objPos;            // the part's own frame, mm: procedural textures move with the part
void main() {
    objPos = vertexPosition;
    fragPos = vec3(matModel * vec4(vertexPosition, 1.0));
    fragNormal = normalize(vec3(matNormal * vec4(vertexNormal, 0.0)));
    gl_Position = mvp * vec4(vertexPosition, 1.0);
})";

// Lighting: the web robot view's model (sky / ground hemisphere fill + one key light, Lambert + GGX with each part's
// colour / metalness / roughness), but the key light rides with the camera (above-left of it) so every part is lit
// evenly from any angle while faces of different orientation keep distinct shades. Linear space -> sRGB. No shadows.
// Procedural surface textures from the part's own coordinates (no UVs needed), faded out once their features get
// smaller than about a pixel so distant parts do not shimmer:
//   matKind 0 PETG print: 0.2 mm layer lines + satin speckle     1 aluminium: brushed streaks along brushAxis
//   matKind 2 steel: fine grain                                  3 Delrin / bought: smooth
const char* FS = R"(#version 330
in vec3 fragPos;
in vec3 fragNormal;
in vec3 objPos;
uniform int matKind;
uniform int brushAxis;
uniform vec4 colDiffuse;
uniform vec3 viewPos;
uniform vec3 keyDir;        // towards the key light, set from the camera each frame
uniform float metalness;
uniform float roughness;
out vec4 finalColor;

const float PI = 3.14159265, EXPOSURE = 2.1;
const vec3 SKY = vec3(0.708, 0.823, 0.991), GROUND = vec3(0.0129, 0.0222, 0.0437);   // web view hemisphere, linear

float hash(vec3 p) {
    p = fract(p * 0.3183099 + 0.1);
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}
float vnoise(vec3 x) {
    vec3 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
               mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float visible(float size_mm) { return clamp(1.5 - length(fwidth(objPos)) / size_mm, 0.0, 1.0); }

void main() {
    vec3 base = pow(colDiffuse.rgb, vec3(2.2));                      // sRGB -> linear
    float rough = roughness;
    if (matKind == 0) {                                              // FDM PETG: layer lines + satin speckle
        float layer = 0.5 + 0.5 * cos(objPos.z * 6.2831853 / 0.2);
        base *= 1.0 - 0.05 * layer * visible(0.2);                 // subtle: never hide engraved IDs or edges
        base *= 0.98 + 0.04 * vnoise(objPos * 3.0) * visible(0.35);
    } else if (matKind == 1) {                                       // brushed aluminium: streaks along the part
        vec3 q = brushAxis == 0 ? objPos.xyz : brushAxis == 1 ? objPos.yzx : objPos.zxy;
        float streak = vnoise(vec3(q.x * 0.04, q.y * 7.0, q.z * 7.0)) * 0.65 + vnoise(vec3(q.x * 0.2, q.y * 25.0, q.z * 25.0)) * 0.35;
        base *= 0.95 + 0.10 * streak * visible(0.15);
        rough = clamp(rough + 0.12 * (streak - 0.5), 0.05, 1.0);
    } else if (matKind == 2) {                                       // machined steel: fine grain
        base *= 0.96 + 0.06 * vnoise(objPos * 12.0) * visible(0.08);
    }

    vec3 n = normalize(fragNormal);
    vec3 v = normalize(viewPos - fragPos);
    if (dot(n, v) < 0.0) n = -n;                                     // open / thin surfaces: light the side we see
    // key light fixed relative to the camera (above-left of it): the whole scene is always lit the same way, and
    // top / front / side faces still get different shades, so shapes and edges read like in the web view
    vec3 l = normalize(keyDir), h = normalize(l + v);
    float ndl = max(dot(n, l), 0.0), ndv = max(dot(n, v), 1e-4), ndh = max(dot(n, h), 0.0), vdh = max(dot(v, h), 0.0);
    vec3 diffuse = base * (1.0 - 0.55 * metalness);
    vec3 hemi = mix(GROUND, SKY, 0.5 * n.z + 0.5) * 0.85;            // sky / ground fill (lower: more face contrast)
    float side = 0.25 * max(dot(n, -l), 0.0);                       // faint back light so faces turned away keep shape
    vec3 c = diffuse * EXPOSURE / PI * (hemi + vec3(1.9) * ndl + vec3(side));
    float a = max(rough * rough, 0.002), a2 = a * a;
    float d = ndh * ndh * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * d * d);
    float Vis = 0.5 / (ndl * sqrt(ndv * ndv * (1.0 - a2) + a2) + ndv * sqrt(ndl * ndl * (1.0 - a2) + a2) + 1e-5);
    vec3 F0 = mix(vec3(0.04), base, metalness);
    vec3 F = F0 + (1.0 - F0) * pow(1.0 - vdh, 5.0);
    c += D * Vis * F * 1.5 * ndl * EXPOSURE * 0.5;
    finalColor = vec4(pow(clamp(c, 0.0, 1.0), vec3(1.0 / 2.2)), colDiffuse.a);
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
    shader_.locs[SHADER_LOC_MATRIX_MODEL] = GetShaderLocation(shader_, "matModel");
    shader_.locs[SHADER_LOC_VECTOR_VIEW] = GetShaderLocation(shader_, "viewPos");
    key_loc_ = GetShaderLocation(shader_, "keyDir");
    metal_loc_ = GetShaderLocation(shader_, "metalness");
    rough_loc_ = GetShaderLocation(shader_, "roughness");
    kind_loc_ = GetShaderLocation(shader_, "matKind");
    axis_loc_ = GetShaderLocation(shader_, "brushAxis");
    for (const Part& p : rig.parts) {
        const std::string& mesh = mesh_of(p);
        if (models_.count(mesh)) continue;
        const std::string path = build_dir + "/" + mesh;
        Model m = LoadModel(path.c_str());
        if (m.meshCount == 0) { std::fprintf(stderr, "renderer: could not load %s\n", path.c_str()); continue; }
        for (int i = 0; i < m.materialCount; ++i) m.materials[i].shader = shader_;
        const BoundingBox bb = GetModelBoundingBox(m);
        centres_[mesh] = Vector3Scale(Vector3Add(bb.min, bb.max), 0.5f);
        const Vector3 ext = Vector3Subtract(bb.max, bb.min);           // brushed along the longest dimension
        brush_axis_[mesh] = ext.x >= ext.y && ext.x >= ext.z ? 0 : ext.y >= ext.z ? 1 : 2;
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
    const int kind = p.material == "petg" ? 0 : p.material == "aluminium" ? 1 : p.material == "steel" ? 2 : 3;
    const int axis = brush_axis_.count(mesh_of(p)) ? brush_axis_.at(mesh_of(p)) : 0;
    SetShaderValue(shader_, kind_loc_, &kind, SHADER_UNIFORM_INT);
    SetShaderValue(shader_, axis_loc_, &axis, SHADER_UNIFORM_INT);
    SetShaderValue(shader_, metal_loc_, &p.metalness, SHADER_UNIFORM_FLOAT);
    SetShaderValue(shader_, rough_loc_, &p.roughness, SHADER_UNIFORM_FLOAT);
    const Matrix world = mul(MatrixScale(0.001f, 0.001f, 0.001f), m);                // mm -> m
    for (int i = 0; i < model.meshCount; ++i) {
        Material& mat = model.materials[model.meshMaterial[i]];
        mat.maps[MATERIAL_MAP_DIFFUSE].color = c;
        DrawMesh(model.meshes[i], mat, world);
    }
}

void Renderer::prepare(const SceneState& s) {
    list_.clear();
    list_.reserve(rig_.parts.size() * 4);
    collect(s, list_);
}

void Renderer::draw(const SceneState& s, const Camera3D& cam) {
    const std::vector<Draw>& list = list_;
    const Vector3 camera_m = cam.position;
    SetShaderValue(shader_, shader_.locs[SHADER_LOC_VECTOR_VIEW], &camera_m, SHADER_UNIFORM_VEC3);
    // key light: behind the camera, up and to the left of it (a camera-mounted light)
    const Vector3 back = Vector3Normalize(Vector3Subtract(cam.position, cam.target));
    const Vector3 right = Vector3Normalize(Vector3CrossProduct(cam.up, back));
    const Vector3 up = Vector3CrossProduct(back, right);
    const Vector3 key = Vector3Normalize(Vector3Add(Vector3Add(Vector3Scale(back, 0.30f), Vector3Scale(up, 0.80f)), Vector3Scale(right, -0.52f)));
    SetShaderValue(shader_, key_loc_, &key, SHADER_UNIFORM_VEC3);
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
