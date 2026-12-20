// racklift_sim - the RackLift5 robot in its rack: real controller + Jolt physics + raylib.
//
//   xmake run racklift_sim                        window: watch the controller run the robot, start tasks
//   xmake run racklift_sim --headless             run the demo cycle, print the feasibility report (exit 1 = FAIL)
//   options: --payload KG   --cycles N   --no-self-lock   --mirror-mouse   --light (light models)   --rig PATH   --config PATH
//            --screenshot FILE.png --at SECONDS   (window: run to that sim time, save the frame, exit)
//            --cam YAW,PITCH,DIST,TX,TY,TZ        (start camera: radians, metres; e.g. for documentation shots)
//
// Window controls (like the dashboard): left-drag orbit, right-drag or Shift+left-drag pan, wheel zoom, M mirror orbit.  A auto cycle (loop) · 1-4 go to shelf on this bay ·
// B other bay · P pick here · L place here · H home · S stop · C clear fault · G ghost racks · +/- sim speed · Space pause
// U mm / cm · R grid + rulers on / off · E edge outlines on / off · T material textures on / off
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>

#include <raylib.h>
#include <raymath.h>
#include <rlgl.h>

#include "control/controller.hpp"
#include "sim/renderer.hpp"
#include "sim/ruler.hpp"
#include "sim/report.hpp"
#include "sim/rig.hpp"
#include "sim/sim_hal.hpp"

using namespace rl;

namespace {

struct Args {
    bool headless = false, no_self_lock = false, mirror_mouse = false, light = false, outlines = false, rulers = true;
    double payload = -1, shot_at = 8.0;
    float cam[6] = {0, 0, 0, 0, 0, 0};
    std::string hide;
    bool has_cam = false;
    std::string shot;
    int cycles = 1;
    std::string rig = "sim/build/rig/robot_rig.json", config = "sim3d/config/robot.json", build = "sim/build";
};

Args parse(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; ++i) {
        auto is = [&](const char* s) { return std::strcmp(argv[i], s) == 0; };
        if (is("--headless")) a.headless = true;
        else if (is("--no-self-lock")) a.no_self_lock = true;
        else if (is("--mirror-mouse")) a.mirror_mouse = true;
        else if (is("--light")) a.light = true;
        else if (is("--no-outlines")) a.outlines = false;
        else if (is("--outlines")) a.outlines = true;
        else if (is("--no-rulers")) a.rulers = false;
        else if (is("--hide") && i + 1 < argc) a.hide = argv[++i];      // comma-separated part keys
        else if (is("--payload") && i + 1 < argc) a.payload = std::atof(argv[++i]);
        else if (is("--cycles") && i + 1 < argc) a.cycles = std::atoi(argv[++i]);
        else if (is("--rig") && i + 1 < argc) a.rig = argv[++i];
        else if (is("--config") && i + 1 < argc) a.config = argv[++i];
        else if (is("--screenshot") && i + 1 < argc) a.shot = argv[++i];
        else if (is("--at") && i + 1 < argc) a.shot_at = std::atof(argv[++i]);
        else if (is("--cam") && i + 1 < argc) {      // yaw,pitch (rad),distance (m),target x,y,z (m)
            a.has_cam = std::sscanf(argv[++i], "%f,%f,%f,%f,%f,%f", &a.cam[0], &a.cam[1], &a.cam[2], &a.cam[3], &a.cam[4], &a.cam[5]) == 6;
        }
        else { std::printf("unknown option %s (see the header of sim3d/src/main.cpp)\n", argv[i]); std::exit(2); }
    }
    return a;
}

// ------------------------------------------------------------------ headless feasibility run
int run_headless(const sim::Rig& rig, const sim::RobotParams& p, const control::Config& cfg, int cycles) {
    sim::SimHal hal(rig, p, cfg);
    control::Controller ctl(hal, cfg);
    ctl.home();
    for (int i = 0; i < cycles; ++i) ctl.run_demo_cycle(false);
    const int expected = 1 + 4 * cycles;
    const double dt = 1.0 / p.physics_hz;
    double t = 0;
    while (t < 120.0 * cycles + 30.0) {
        hal.tick(dt);
        ctl.step();
        t += dt;
        if (ctl.idle() || ctl.status().mode == "fault") break;
    }
    const auto st = ctl.status();
    std::printf("RackLift5 feasibility run: demo cycle x%d (pick bay 0 shelf 1 -> place bay 1 shelf 2 -> back)\n", cycles);
    std::printf("  robot %.2f kg (CAD estimate) + payload %.2f kg; drives: 2x %.2f N.m stall, %.0f rpm; self-locking: %s\n\n",
                rig.robot_kg, p.payload_kg, p.drive_stall_nm, p.drive_rpm, p.self_locking ? "yes" : "no");
    const sim::Report r = sim::make_report(rig, p, hal, st, t, expected);
    std::printf("%s", r.text().c_str());
    return r.level >= 2 ? 1 : 0;
}

// ------------------------------------------------------------------ window
struct Orbit {
    // the web view's default camera: position (520, 440, 680), target (180, 250, -40) mm in its y-up frame
    Vector3 target{0.18f, 0.04f, 0.25f};
    float yaw = -1.1303f, pitch = 0.2345f, dist = 0.8186f;
    Camera3D cam() const {
        Camera3D c{};
        c.target = target;
        c.position = Vector3Add(target, {dist * std::cos(pitch) * std::cos(yaw), dist * std::cos(pitch) * std::sin(yaw), dist * std::sin(pitch)});
        c.up = {0, 0, 1};
        c.fovy = 42;                                    // same as the web view
        c.projection = CAMERA_PERSPECTIVE;
        return c;
    }
    bool mirror = false;   // flip the orbit drag direction (key M / HUD button / --mirror-mouse)
    // Same feel as the dashboard (THREE.js OrbitControls): left-drag orbits and the scene follows the mouse;
    // right-drag, or Shift / Ctrl + left-drag (trackpad), pans the scene with the mouse; wheel / two fingers zoom.
    void update(bool mouse_free) {
        if (!mouse_free) return;
        Vector2 d = GetMouseDelta();
        const bool mod = IsKeyDown(KEY_LEFT_SHIFT) || IsKeyDown(KEY_RIGHT_SHIFT) || IsKeyDown(KEY_LEFT_CONTROL) || IsKeyDown(KEY_RIGHT_CONTROL);
        const bool pan = IsMouseButtonDown(MOUSE_BUTTON_RIGHT) || (IsMouseButtonDown(MOUSE_BUTTON_LEFT) && mod);
        if (pan) {
            Vector3 right{-std::sin(yaw), std::cos(yaw), 0};                     // camera's right on screen
            target = Vector3Subtract(target, Vector3Scale(right, d.x * 0.0012f * dist));
            target.z += d.y * 0.0012f * dist;
        } else if (IsMouseButtonDown(MOUSE_BUTTON_LEFT)) {
            const float k = mirror ? -0.006f : 0.006f;
            yaw -= d.x * k;
            pitch = Clamp(pitch + d.y * k, -1.4f, 1.4f);
        }
        dist = Clamp(dist * (1.0f - GetMouseWheelMove() * 0.08f), 0.15f, 6.0f);
    }
};

// HUD fonts (sim3d/assets/fonts, IBM Plex, SIL Open Font License): Sans for labels and buttons, Mono for live
// readings so digits stay aligned. Loaded at 2x for sharp text on high-DPI screens; raylib's font if a file is missing.
struct Fonts { Font sans{}, bold{}, mono{}; };
Fonts g_font;
Font load_font(const char* file) {
    const std::string path = std::string("sim3d/assets/fonts/") + file;
    int cps[97];                                         // printable ASCII + middle dot + degree sign
    for (int i = 0; i < 95; ++i) cps[i] = 32 + i;
    cps[95] = 0x00B7;
    cps[96] = 0x00B0;
    Font f = LoadFontEx(path.c_str(), 64, cps, 97);
    if (f.texture.id == 0 || f.glyphCount == 0) return GetFontDefault();
    GenTextureMipmaps(&f.texture);
    SetTextureFilter(f.texture, TEXTURE_FILTER_TRILINEAR);
    return f;
}
void text(const Font& f, const char* s, float x, float y, float size, Color c) { DrawTextEx(f, s, {x, y}, size, 0.0f, c); }

bool button(Rectangle r, const char* label, bool active = false) {
    const bool hover = CheckCollisionPointRec(GetMousePosition(), r);
    DrawRectangleRec(r, active ? Color{37, 99, 235, 255} : hover ? Color{51, 65, 85, 255} : Color{30, 41, 59, 255});
    DrawRectangleLinesEx(r, 1, Color{71, 85, 105, 255});
    text(g_font.sans, label, r.x + 10, r.y + (r.height - 15) / 2, 15, RAYWHITE);
    return hover && IsMouseButtonPressed(MOUSE_BUTTON_LEFT);
}

// the rack seen from the front: bays across, shelves up; robot, load and crossing locks
void draw_rack_map(Rectangle area, const sim::Rig& rig, const sim::SimHal& hal) {
    DrawRectangleRec(area, Color{15, 23, 42, 230});
    DrawRectangleLinesEx(area, 1, Color{51, 65, 85, 255});
    text(g_font.bold, "RACK  ·  front view", area.x + 10, area.y + 6, 13, Color{148, 163, 184, 255});
    const float x0 = area.x + 40, x1 = area.x + area.width - 40, z0 = area.y + area.height - 22, z1 = area.y + 34;
    const double xr = rig.bay_pitch * (rig.bays - 1), zr = rig.climb_max;
    auto X = [&](double x) { return float(x0 + (x1 - x0) * x / xr); };
    auto Z = [&](double z) { return float(z0 - (z0 - z1) * z / zr); };
    for (int b = 0; b < rig.bays; ++b) {
        DrawLineEx({X(rig.bay_pitch * b), Z(0)}, {X(rig.bay_pitch * b), Z(zr)}, 3, Color{100, 116, 139, 255});
        text(g_font.sans, TextFormat("BAY %d", b), X(rig.bay_pitch * b) - 16, z0 + 5, 12, Color{148, 163, 184, 255});
        for (size_t s = 0; s < rig.shelves_z.size(); ++s) {
            DrawLineEx({X(rig.bay_pitch * b) + 6, Z(rig.shelves_z[s])}, {X(rig.bay_pitch * b) + 34, Z(rig.shelves_z[s])}, 2, Color{71, 85, 105, 255});
            text(g_font.mono, TextFormat("S%d", int(s) + 1), X(rig.bay_pitch * b) + 38, Z(rig.shelves_z[s]) - 7, 11, Color{100, 116, 139, 255});
        }
        const bool locked = hal.crossing_locked(b);
        DrawCircleV({X(rig.bay_pitch * b), Z(0)}, 7, locked ? Color{220, 38, 38, 255} : Color{34, 197, 94, 255});
    }
    DrawLineEx({X(0), Z(0)}, {X(xr), Z(0)}, 3, Color{100, 116, 139, 255});
    double lx, ly, lz;
    hal.load_pose(lx, ly, lz);
    DrawRectangleV({X(lx) + 8, Z(lz + 3.6) - 12}, {22, 10}, Color{234, 179, 8, 255});
    DrawRectangleV({X(hal.x()) - 7, Z(hal.z()) - 30}, {14, 30}, Color{46, 142, 230, 255});
    text(g_font.sans, "deadbolt:  red locked  ·  green unlocked", area.x + 10, area.y + 22, 11, Color{100, 116, 139, 255});
}

int run_window(const sim::Rig& rig, const sim::RobotParams& p, const control::Config& cfg, const std::string& build,
               const std::string& shot, double shot_at, bool mirror_mouse, bool light, const float* cam0, bool outlines,
               const std::string& hide, bool rulers) {
    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_WINDOW_RESIZABLE | FLAG_VSYNC_HINT | FLAG_WINDOW_HIGHDPI);
    InitWindow(1440, 900, "RackLift5 sim - controller + Jolt physics");
    g_font = {load_font("IBMPlexSans-Medium.ttf"), load_font("IBMPlexSans-SemiBold.ttf"), load_font("IBMPlexMono-Medium.ttf")};
    rlSetClipPlanes(0.02, 50.0);                        // the scene is ~1 m: a tight depth range keeps faces in order
    SetTargetFPS(60);
    sim::Renderer renderer(rig, build, light);
    renderer.outlines = outlines;
    for (size_t b = 0; b < hide.size();) {
        size_t e = hide.find(',', b);
        renderer.hidden.insert(hide.substr(b, e == std::string::npos ? std::string::npos : e - b));
        b = e == std::string::npos ? hide.size() : e + 1;
    }
    sim::SimHal hal(rig, p, cfg);
    control::Controller ctl(hal, cfg);
    ctl.home();
    ctl.run_demo_cycle(true);
    Orbit orbit;
    orbit.mirror = mirror_mouse;
    if (cam0) { orbit.yaw = cam0[0]; orbit.pitch = cam0[1]; orbit.dist = cam0[2]; orbit.target = {cam0[3], cam0[4], cam0[5]}; }
    double speed = 1.0, acc = 0;
    bool paused = false, ghost = true, units_cm = false, show_ruler = rulers;
    const sim::Ruler ruler = sim::Ruler::for_rack(rig);
    const double dt = 1.0 / p.physics_hz;
    const Rectangle panel{12, 12, 430, 740};

    while (!WindowShouldClose()) {
        const auto st = ctl.status();
        const int bay = st.bay, other = (bay + 1) % rig.bays;
        // keys
        if (IsKeyPressed(KEY_A)) { ctl.stop(); ctl.run_demo_cycle(true); }
        for (int s = 0; s < 4; ++s) if (IsKeyPressed(KEY_ONE + s)) ctl.go_to(bay, s);
        if (IsKeyPressed(KEY_B)) ctl.go_to(other, std::max(0, st.shelf));
        if (IsKeyPressed(KEY_P)) ctl.pick(bay, std::max(0, st.shelf));
        if (IsKeyPressed(KEY_L)) ctl.place(bay, std::max(0, st.shelf));
        if (IsKeyPressed(KEY_H)) ctl.home();
        if (IsKeyPressed(KEY_S)) ctl.stop();
        if (IsKeyPressed(KEY_C)) ctl.clear_fault();
        if (IsKeyPressed(KEY_G)) ghost = !ghost;
        if (IsKeyPressed(KEY_M)) orbit.mirror = !orbit.mirror;
        if (IsKeyPressed(KEY_U)) units_cm = !units_cm;
        if (IsKeyPressed(KEY_E)) renderer.outlines = !renderer.outlines;
        if (IsKeyPressed(KEY_T)) renderer.textures = !renderer.textures;
        if (IsKeyPressed(KEY_R)) show_ruler = !show_ruler;
        if (IsKeyPressed(KEY_SPACE)) paused = !paused;
        if (IsKeyPressed(KEY_EQUAL) || IsKeyPressed(KEY_KP_ADD)) speed = std::min(8.0, speed * 2);
        if (IsKeyPressed(KEY_MINUS) || IsKeyPressed(KEY_KP_SUBTRACT)) speed = std::max(0.125, speed / 2);

        // simulate: fixed physics step, the controller ticks with it
        if (!shot.empty()) acc = std::max(0.0, shot_at - hal.now_s());           // screenshot mode: jump to the time
        if (!paused) {
            acc += shot.empty() ? GetFrameTime() * speed : 0.0;
            for (int n = 0; acc >= dt && n < (shot.empty() ? 4000 : 1000000); ++n) { hal.tick(dt); ctl.step(); acc -= dt; }
        }
        orbit.update(!CheckCollisionPointRec(GetMousePosition(), panel));
        const auto now = ctl.status();                  // after this frame's simulation (the HUD shows the present)

        sim::SceneState sc;
        sc.x = hal.x(); sc.z = hal.z(); sc.swivel = hal.swivel(); sc.fork = hal.fork(); sc.ghost_rack = ghost;
        for (int b = 0; b < rig.bays; ++b) { sc.crossing_deg.push_back(hal.crossing_deg(b)); sc.crossing_locked.push_back(hal.crossing_locked(b)); }
        hal.load_pose(sc.load_x, sc.load_y, sc.load_z);

        BeginDrawing();
        ClearBackground(Color{16, 21, 31, 255});
        const Camera3D cam = orbit.cam();
        renderer.prepare(sc);
        renderer.begin(cam, Color{16, 21, 31, 255});
        renderer.draw(sc, cam);
        if (show_ruler) { ruler.draw_grid(); ruler.draw_3d(); }
        renderer.end();
        if (show_ruler) ruler.draw_labels(cam, g_font.mono, units_cm);

        // HUD
        DrawRectangleRec(panel, Color{18, 24, 34, 235});
        DrawRectangleLinesEx(panel, 1, Color{51, 65, 85, 255});
        int y = 22;
        auto line = [&](const char* txt, Color c = RAYWHITE, int size = 16, const Font* f = nullptr) {
            text(f ? *f : g_font.sans, txt, 26, float(y), float(size), c); y += size + 6; };
        auto value = [&](const char* txt, Color c = Color{226, 232, 240, 255}) { line(txt, c, 15, &g_font.mono); };
        line("RACKLIFT5  SIM", Color{226, 232, 240, 255}, 24, &g_font.bold);
        line("real controller (src/control)  ·  Jolt physics", Color{148, 163, 184, 255}, 13);
        y += 6;
        Color mode_c = now.mode == "fault" ? Color{248, 113, 113, 255} : now.mode == "idle" ? Color{148, 163, 184, 255} : Color{74, 222, 128, 255};
        line(TextFormat("mode: %s   tasks done: %d", now.mode.c_str(), now.tasks_done), mode_c);
        line(TextFormat("task: %s", now.task.empty() ? "-" : now.task.c_str()));
        line(TextFormat("step: %s", now.step.empty() ? "-" : now.step.c_str()), Color{56, 189, 248, 255});
        if (!now.fault.empty()) line(TextFormat("FAULT: %.60s", now.fault.c_str()), Color{248, 113, 113, 255}, 13);
        y += 6;
        const double uk = units_cm ? 0.1 : 1.0;
        const char* un = units_cm ? "cm" : "mm";
        value(TextFormat("where: bay %d, %s", now.bay, now.shelf >= 0 ? TextFormat("shelf %d", now.shelf + 1) : "between shelves"));
        value(TextFormat("x %.1f  z %.1f %s", hal.x() * uk, hal.z() * uk, un));
        value(TextFormat("legs %.0f°   fork %.1f %s   %s", hal.swivel(), hal.fork() * uk, un, hal.carrying() ? "CARRYING LOAD" : "empty"));
        value(TextFormat("drive duty %+.2f   force %.0f N (motors can give %.0f N)", hal.duty(), hal.drive_force(), hal.drive_available()));
        value(TextFormat("weight %.0f N   stall %.0f N   rated %.0f N", hal.weight_n(), hal.stall_force_total(), hal.rated_force_total()));
        value(TextFormat("load cell %.0f g   sim %.0f s at %.2fx%s", hal.load_cell_g(), hal.now_s(), speed, paused ? " PAUSED" : ""));
        if (!hal.faults().empty()) line(TextFormat("RACK: %.62s", hal.faults().back().c_str()), Color{251, 146, 60, 255}, 12);
        y += 8;
        float bx = 26, bw = 128;
        if (button({bx, float(y), bw, 28}, "Auto cycle")) { ctl.stop(); ctl.run_demo_cycle(true); }
        if (button({bx + bw + 6, float(y), bw, 28}, "Home")) ctl.home();
        if (button({bx + 2 * (bw + 6), float(y), bw, 28}, "Stop")) ctl.stop();
        y += 34;
        for (int s = 0; s < 4; ++s) if (button({bx + s * 98.f, float(y), 92, 28}, TextFormat("Shelf %d", s + 1), now.shelf == s)) ctl.go_to(bay, s);
        y += 34;
        if (button({bx, float(y), bw, 28}, TextFormat("Go to bay %d", (now.bay + 1) % rig.bays))) ctl.go_to(other, std::max(0, now.shelf));
        if (button({bx + bw + 6, float(y), bw, 28}, "Pick here")) ctl.pick(bay, std::max(0, now.shelf));
        if (button({bx + 2 * (bw + 6), float(y), bw, 28}, "Place here")) ctl.place(bay, std::max(0, now.shelf));
        y += 34;
        if (button({bx, float(y), bw, 28}, paused ? "Resume" : "Pause")) paused = !paused;
        if (button({bx + bw + 6, float(y), bw, 28}, "Clear fault")) ctl.clear_fault();
        if (button({bx + 2 * (bw + 6), float(y), bw, 28}, ghost ? "Racks: ghost" : "Racks: solid")) ghost = !ghost;
        y += 34;
        if (button({bx, float(y), 2 * bw + 6, 28}, orbit.mirror ? "Mouse: mirrored (M)" : "Mouse: like dashboard (M)", orbit.mirror)) orbit.mirror = !orbit.mirror;
        if (button({bx + 2 * (bw + 6), float(y), bw, 28}, units_cm ? "Units: cm (U)" : "Units: mm (U)")) units_cm = !units_cm;
        y += 34;
        if (button({bx, float(y), 2 * bw + 6, 28}, show_ruler ? "Grid + rulers: on (R)" : "Grid + rulers: off (R)", show_ruler)) show_ruler = !show_ruler;
        y += 38;
        line("left-drag orbit  ·  right-drag or Shift+drag pan", Color{100, 116, 139, 255}, 13);
        line("wheel / two fingers zoom  ·  +/- sim speed", Color{100, 116, 139, 255}, 13);

        const int W = GetScreenWidth(), H = GetScreenHeight();
        draw_rack_map({float(W - 330), float(H - 300), 318, 288}, rig, hal);
        text(g_font.mono, TextFormat("%d fps", GetFPS()), float(W - 80), 12, 14, Color{100, 116, 139, 255});
        const bool take = !shot.empty() && hal.now_s() >= shot_at - dt;
        if (take) {                                     // read the frame before the buffer swap (macOS clears it)
            rlDrawRenderBatchActive();                  // flush the batched 2D HUD first
            Image img = LoadImageFromScreen();
            ExportImage(img, shot.c_str());
            UnloadImage(img);
        }
        EndDrawing();
        if (take) break;
    }
    for (Font* f : {&g_font.sans, &g_font.bold, &g_font.mono})
        if (f->texture.id != GetFontDefault().texture.id) UnloadFont(*f);
    CloseWindow();
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    Args a = parse(argc, argv);
    try {
        sim::Rig rig = sim::load_rig(a.rig);
        sim::RobotParams p = sim::load_params(a.config);
        if (a.payload >= 0) p.payload_kg = a.payload;
        if (a.no_self_lock) p.self_locking = false;
        control::Config cfg = sim::make_control_config(rig, p);
        if (a.headless) return run_headless(rig, p, cfg, a.cycles);
        SetTraceLogLevel(LOG_WARNING);
        return run_window(rig, p, cfg, a.build, a.shot, a.shot_at, a.mirror_mouse, a.light, a.has_cam ? a.cam : nullptr, a.outlines, a.hide, a.rulers);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "racklift_sim: %s\n", e.what());
        return 2;
    }
}
