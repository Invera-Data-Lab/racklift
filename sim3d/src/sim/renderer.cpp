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

// Lighting = the web robot view's exactly (three.js r160 MeshStandardMaterial, see the shader); optional procedural
// textures and CAD-style outlines (EDGE_FS) are off by default so the sim matches the web view.
// Procedural surface textures from the part's own coordinates (no UVs needed), faded out once their features get
// smaller than about a pixel so distant parts do not shimmer:
//   matKind 0 PETG print: 0.2 mm layer lines + satin speckle     1 aluminium: brushed streaks along brushAxis
//   matKind 2 steel: fine grain                                  3 Delrin / bought: smooth
const char* FS = R"(#version 330
in vec3 fragPos;
in vec3 fragNormal;
in vec3 objPos;
uniform int matKind;
uniform int textures;       // 0: plain colours like the web view (default), 1: procedural material textures
uniform int brushAxis;
uniform vec4 colDiffuse;
uniform vec3 viewPos;
uniform float metalness;
uniform float roughness;
uniform float objectId;     // per part instance, for the outline pass (borders between touching parts)
layout(location = 0) out vec4 finalColor;
layout(location = 1) out vec4 outNormalId;

const float PI = 3.14159265;
const vec3 SUN_DIR = normalize(vec3(350.0, -520.0, 750.0));
const vec3 SKY = vec3(0.7084, 0.8228, 0.9911), GROUND = vec3(0.0129, 0.0222, 0.0437);   // #dbeafe / #1e293b, linear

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
    if (textures == 0) {
    } else if (matKind == 0) {                                       // FDM PETG: layer lines + satin speckle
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

    // three.js r160 MeshStandardMaterial with the web view's lights (physical units, no tone mapping):
    //   HemisphereLight(#dbeafe, #1e293b, 1.35) + DirectionalLight(white, 1.5) at (350, 750, 520) in the web view's
    //   y-up frame = (350, -520, 750) here. Lambert diffuse * (1 - metalness) + GGX (Smith-correlated, Schlick).
    vec3 n = normalize(fragNormal);
    vec3 v = normalize(viewPos - fragPos);
    if (dot(n, v) < 0.0) n = -n;
    vec3 l = SUN_DIR, h = normalize(l + v);
    float ndl = clamp(dot(n, l), 0.0, 1.0), ndv = clamp(dot(n, v), 1e-4, 1.0), ndh = clamp(dot(n, h), 0.0, 1.0), vdh = clamp(dot(v, h), 0.0, 1.0);
    vec3 diffuse = base * (1.0 - metalness);
    vec3 hemi = mix(GROUND, SKY, 0.5 * n.z + 0.5) * 1.35;
    vec3 c = diffuse / PI * (hemi + vec3(1.5) * ndl);               // physical light units (three.js r155+), measured
    float r = max(rough, 0.0525), a = r * r, a2 = a * a;
    float d = ndh * ndh * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * d * d);
    float gv = ndl * sqrt(a2 + (1.0 - a2) * ndv * ndv), gl = ndv * sqrt(a2 + (1.0 - a2) * ndl * ndl);
    float Vis = 0.5 / max(gv + gl, 1e-6);
    vec3 F0 = mix(vec3(0.04), base, metalness);
    vec3 F = F0 + (1.0 - F0) * pow(1.0 - vdh, 5.0);
    c += F * (Vis * D) * 1.5 * ndl;
    finalColor = vec4(pow(clamp(c, 0.0, 1.0), vec3(1.0 / 2.2)), colDiffuse.a);
    outNormalId = vec4(n * 0.5 + 0.5, objectId);
})";

// Outline pass ("shaded with edges"): darkens pixels where the depth steps (silhouettes), the surface turns (creases)
// or the part changes (two touching parts of the same colour still get a border).
const char* EDGE_FS = R"(#version 330
in vec2 fragTexCoord;
uniform sampler2D texture0;     // scene colour
uniform sampler2D normalTex;    // rgb normal, a part id
uniform sampler2D depthTex;
uniform vec2 texel;
uniform float nearP;
uniform float farP;
uniform float strength;
out vec4 finalColor;
float lin(float d) { return nearP * farP / (farP - d * (farP - nearP)); }
void main() {
    vec2 uv = fragTexCoord;
    vec4 c = texture(texture0, uv);
    float d0 = texture(depthTex, uv).r;
    vec4 n0 = texture(normalTex, uv);
    vec2 off[4] = vec2[](vec2(texel.x, 0.0), vec2(-texel.x, 0.0), vec2(0.0, texel.y), vec2(0.0, -texel.y));
    // depth steps are tested on 1 - depth (proportional to 1/z): it changes linearly across any flat face on screen,
    // so tilted faces give no false edges and only real steps between surfaces show
    float edge = 0.0, w0 = 1.0 - d0, wsum = 0.0;
    bool bg0 = d0 >= 1.0;
    for (int i = 0; i < 4; ++i) {
        vec2 q = uv + off[i];
        float d1 = texture(depthTex, q).r;
        vec4 n1 = texture(normalTex, q);
        bool bg1 = d1 >= 1.0;
        if (bg0 != bg1) { edge = 1.0; continue; }                                  // silhouette against the background
        if (bg0) continue;
        wsum += 1.0 - d1;
        edge = max(edge, smoothstep(0.10, 0.45, 1.0 - dot(n0.xyz * 2.0 - 1.0, n1.xyz * 2.0 - 1.0)));   // crease
        if (abs(n1.a - n0.a) > 0.002) edge = max(edge, 0.75);                    // another part
    }
    if (!bg0) edge = max(edge, smoothstep(0.004, 0.02, abs(wsum - 4.0 * w0) / max(w0, 1e-7)));   // depth step
    finalColor = vec4(mix(c.rgb, vec3(0.03, 0.04, 0.06), edge * strength), 1.0);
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

// raylib allocates depth textures "unsized" and macOS then picks 16 bits, which cannot separate a part's front and
// back faces at 1 m. Re-specify the texture as 24-bit through the OpenGL entry points GLFW already resolved.
#if defined(_WIN32)
#define RL_GLAPI __stdcall
#else
#define RL_GLAPI
#endif
extern "C" void* glfwGetProcAddress(const char* name);
void depth_texture_24bit(unsigned int tex, int w, int h) {
    using BindTex = void(RL_GLAPI*)(unsigned int, unsigned int);
    using TexImage = void(RL_GLAPI*)(unsigned int, int, int, int, int, int, unsigned int, unsigned int, const void*);
    auto bind = reinterpret_cast<BindTex>(glfwGetProcAddress("glBindTexture"));
    auto image = reinterpret_cast<TexImage>(glfwGetProcAddress("glTexImage2D"));
    if (!bind || !image) return;
    constexpr unsigned int TEXTURE_2D = 0x0DE1, DEPTH_COMPONENT24 = 0x81A6, DEPTH_COMPONENT = 0x1902, UNSIGNED_INT = 0x1405;
    bind(TEXTURE_2D, tex);
    image(TEXTURE_2D, 0, int(DEPTH_COMPONENT24), w, h, 0, DEPTH_COMPONENT, UNSIGNED_INT, nullptr);
    bind(TEXTURE_2D, 0);
}

}  // namespace

Renderer::Renderer(const Rig& rig, const std::string& build_dir, bool light) : rig_(rig), light_(light) {
    shader_ = LoadShaderFromMemory(VS, FS);
    shader_.locs[SHADER_LOC_MATRIX_NORMAL] = GetShaderLocation(shader_, "matNormal");
    shader_.locs[SHADER_LOC_MATRIX_MODEL] = GetShaderLocation(shader_, "matModel");
    shader_.locs[SHADER_LOC_VECTOR_VIEW] = GetShaderLocation(shader_, "viewPos");
    id_loc_ = GetShaderLocation(shader_, "objectId");
    edge_ = LoadShaderFromMemory(nullptr, EDGE_FS);
    edge_normal_loc_ = GetShaderLocation(edge_, "normalTex");
    edge_depth_loc_ = GetShaderLocation(edge_, "depthTex");
    metal_loc_ = GetShaderLocation(shader_, "metalness");
    rough_loc_ = GetShaderLocation(shader_, "roughness");
    kind_loc_ = GetShaderLocation(shader_, "matKind");
    tex_loc_ = GetShaderLocation(shader_, "textures");
    axis_loc_ = GetShaderLocation(shader_, "brushAxis");
    build_dir_ = build_dir;
    load_models();
}

void Renderer::set_light(bool light) {
    if (light == light_) return;
    light_ = light;
    load_models();                                              // the other detail set loads the first time it is used
}

void Renderer::load_models() {
    for (const Part& p : rig_.parts) {
        const std::string& mesh = mesh_of(p);
        if (models_.count(mesh)) continue;
        const std::string path = build_dir_ + "/" + mesh;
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
    free_target();
    UnloadShader(edge_);
    UnloadShader(shader_);
}

void Renderer::free_target() {
    if (fbo_) { rlUnloadFramebuffer(fbo_); rlUnloadTexture(color_tex_); rlUnloadTexture(normal_tex_); rlUnloadTexture(depth_tex_); }
    fbo_ = color_tex_ = normal_tex_ = depth_tex_ = 0;
}

void Renderer::ensure_target(int w, int h) {
    if (fbo_ && w == tw_ && h == th_) return;
    free_target();
    tw_ = w; th_ = h;
    fbo_ = rlLoadFramebuffer();
    color_tex_ = rlLoadTexture(nullptr, w, h, RL_PIXELFORMAT_UNCOMPRESSED_R8G8B8A8, 1);
    normal_tex_ = rlLoadTexture(nullptr, w, h, RL_PIXELFORMAT_UNCOMPRESSED_R8G8B8A8, 1);
    depth_tex_ = rlLoadTextureDepth(w, h, false);
    depth_texture_24bit(depth_tex_, w, h);
    rlTextureParameters(color_tex_, RL_TEXTURE_MAG_FILTER, RL_TEXTURE_FILTER_LINEAR);   // smooth when scaled up
    rlEnableFramebuffer(fbo_);
    rlFramebufferAttach(fbo_, color_tex_, RL_ATTACHMENT_COLOR_CHANNEL0, RL_ATTACHMENT_TEXTURE2D, 0);
    rlFramebufferAttach(fbo_, normal_tex_, RL_ATTACHMENT_COLOR_CHANNEL1, RL_ATTACHMENT_TEXTURE2D, 0);
    rlFramebufferAttach(fbo_, depth_tex_, RL_ATTACHMENT_DEPTH, RL_ATTACHMENT_TEXTURE2D, 0);
    if (!rlFramebufferComplete(fbo_)) std::fprintf(stderr, "renderer: outline framebuffer incomplete\n");
    rlDisableFramebuffer();
}

void Renderer::begin(const Camera3D& cam, Color background) {
    const float k = std::clamp(render_scale, 0.25f, 1.0f);    // 3D drawn at a fraction of the screen's pixels
    ensure_target(std::max(1, int(GetRenderWidth() * k)), std::max(1, int(GetRenderHeight() * k)));
    rlDrawRenderBatchActive();
    rlEnableFramebuffer(fbo_);
    rlViewport(0, 0, tw_, th_);
    rlActiveDrawBuffers(2);
    rlClearColor(background.r, background.g, background.b, background.a);
    rlClearScreenBuffers();
    BeginMode3D(cam);
}

void Renderer::end() {
    EndMode3D();
    rlDrawRenderBatchActive();
    rlActiveDrawBuffers(1);
    rlDisableFramebuffer();
    rlViewport(0, 0, GetRenderWidth(), GetRenderHeight());
    // composite to the screen through the outline shader (the target is stored upside down)
    const Texture2D colour{color_tex_, tw_, th_, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8};
    const Texture2D normal{normal_tex_, tw_, th_, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8};
    const Texture2D depth{depth_tex_, tw_, th_, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8};
    const Vector2 texel{1.0f / tw_, 1.0f / th_};
    const float nearp = float(rlGetCullDistanceNear()), farp = float(rlGetCullDistanceFar()), strength = outlines ? 0.85f : 0.0f;
    BeginShaderMode(edge_);
    SetShaderValueTexture(edge_, edge_normal_loc_, normal);
    SetShaderValueTexture(edge_, edge_depth_loc_, depth);
    SetShaderValue(edge_, GetShaderLocation(edge_, "texel"), &texel, SHADER_UNIFORM_VEC2);
    SetShaderValue(edge_, GetShaderLocation(edge_, "nearP"), &nearp, SHADER_UNIFORM_FLOAT);
    SetShaderValue(edge_, GetShaderLocation(edge_, "farP"), &farp, SHADER_UNIFORM_FLOAT);
    SetShaderValue(edge_, GetShaderLocation(edge_, "strength"), &strength, SHADER_UNIFORM_FLOAT);
    DrawTexturePro(colour, {0, 0, float(tw_), -float(th_)}, {0, 0, float(GetScreenWidth()), float(GetScreenHeight())}, {0, 0}, 0, WHITE);
    EndShaderMode();
}

void Renderer::collect(const SceneState& s, std::vector<Draw>& out) const {
    const Matrix P2H = from_rows(rig_.pod_to_hub);
    const Matrix robot = T(s.x, 0, s.z);
    const double rail_z[2] = {rig_.rail_z_lower, rig_.rail_z_upper};
    const double climb_ang = (s.z + s.x) / rig_.climb_pinion_r;                      // rad, pinion rolling on the rack
    for (const Part& p : rig_.parts) {
        if (hidden.count(p.key)) continue;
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

void Renderer::draw_part(const Part& p, const Matrix& m, bool ghost, int instance) {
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
    const float id = std::fmod(float(instance) * 0.61803398f, 1.0f);                // spread ids over 0..1 (8-bit target)
    SetShaderValue(shader_, id_loc_, &id, SHADER_UNIFORM_FLOAT);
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
    const int tex = textures ? 1 : 0;
    SetShaderValue(shader_, tex_loc_, &tex, SHADER_UNIFORM_INT);
    std::vector<Draw> clear;
    int instance = 0;
    rlDrawRenderBatchActive();
    rlDisableColorBlend();          // opaque: write normal + part id exactly (blending would mix hidden parts in)
    for (const Draw& d : list) {
        const bool ghost = s.ghost_rack && d.part->key == "rack_bays";
        if (d.part->rgba[3] < 255 || ghost) { clear.push_back(d); continue; }
        draw_part(*d.part, d.m, false, ++instance);
    }
    rlDrawRenderBatchActive();
    rlEnableColorBlend();
    rlActiveDrawBuffers(1);                                     // see-through parts and overlays: colour only, no outlines
    // see-through parts last, farthest first: blending only looks right when each one is laid over what is behind it
    const Vector3 cam_mm = Vector3Scale(camera_m, 1000.0f);
    auto dist = [&](const Draw& d) {
        auto c = centres_.find(mesh_of(*d.part));
        const Vector3 local = c == centres_.end() ? Vector3{0, 0, 0} : c->second;
        return Vector3DistanceSqr(Vector3Transform(local, d.m), cam_mm);
    };
    std::sort(clear.begin(), clear.end(), [&](const Draw& a, const Draw& b) { return dist(a) > dist(b); });
    rlDisableDepthMask();
    for (const Draw& d : clear) draw_part(*d.part, d.m, s.ghost_rack && d.part->key == "rack_bays", 0);
    rlEnableDepthMask();
}

}  // namespace rl::sim
