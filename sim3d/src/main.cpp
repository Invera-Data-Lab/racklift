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
#include "sim/hmi.hpp"
#include "sim/renderer.hpp"
#include "sim/ruler.hpp"
#include "sim/report.hpp"
#include "sim/rig.hpp"
#include "sim/sim_hal.hpp"

using namespace rl;

namespace {

struct Args {
    bool headless = false, no_self_lock = false, mirror_mouse = false, light = false, outlines = false, rulers = true, realistic = true;
    double payload = -1, shot_at = 8.0;
    float cam[6] = {0, 0, 0, 0, 0, 0};
    std::string hide;
    int bench = 0;
    float scale = 0.75f;
    int tab = 0;                                    // 3D render scale (75 %: smooth on high-DPI screens)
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
        else if (is("--ideal")) a.realistic = false;              // device model (default REALISTIC)
        else if (is("--realistic")) a.realistic = true;
        else if (is("--tab") && i + 1 < argc) a.tab = std::atoi(argv[++i]);      // start tab: 0 OPERATE, 1 DEVICES, 2 SETTINGS
        else if (is("--scale") && i + 1 < argc) a.scale = float(std::atof(argv[++i]));   // 3D render scale (0.25 .. 1)
        else if (is("--no-outlines")) a.outlines = false;
        else if (is("--outlines")) a.outlines = true;
        else if (is("--no-rulers")) a.rulers = false;
        else if (is("--bench") && i + 1 < argc) a.bench = std::atoi(argv[++i]);   // time N frames: simulation vs drawing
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
int run_headless(const sim::Rig& rig, const sim::RobotParams& p, const control::Config& cfg, int cycles, sim::Fidelity fid) {
    sim::SimHal hal(rig, p, cfg, fid);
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
    std::printf("  robot %.2f kg (CAD estimate) + payload %.2f kg; drives: 2x %.2f N.m stall, %.0f rpm; self-locking: %s; devices: %s\n\n",
                rig.robot_kg, p.payload_kg, p.drive_stall_nm, p.drive_rpm, p.self_locking ? "yes" : "no",
                fid == sim::Fidelity::Realistic ? "REALISTIC" : "IDEAL");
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
sim::hmi::Fonts g_font;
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

// the rack seen from the front: bays across, shelves up; robot, load and crossing locks
void draw_rack_map(Rectangle area, const sim::Rig& rig, const sim::SimHal& hal) {
    namespace H = sim::hmi;
    const H::Ui ui{g_font};
    ui.section(area, "RACK  ·  FRONT VIEW");
    const float x0 = area.x + 40, x1 = area.x + area.width - 40, z0 = area.y + area.height - 22, z1 = area.y + 50;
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
        ui.lamp({X(rig.bay_pitch * b), Z(0)}, 6, locked ? H::ALARM_C : H::RUN_C, true);
    }
    DrawLineEx({X(0), Z(0)}, {X(xr), Z(0)}, 3, Color{100, 116, 139, 255});
    double lx, ly, lz;
    hal.load_pose(lx, ly, lz);
    DrawRectangleV({X(lx) + 8, Z(lz + 3.6) - 12}, {22, 10}, Color{234, 179, 8, 255});
    DrawRectangleV({X(hal.x()) - 7, Z(hal.z()) - 30}, {14, 30}, Color{46, 142, 230, 255});
    ui.label("deadbolt  red = locked  ·  green = unlocked", area.x + 10, area.y + 26, 10, H::DIM);
}

int run_window(const sim::Rig& rig, const sim::RobotParams& p, const control::Config& cfg, const std::string& build,
               const std::string& shot, double shot_at, bool mirror_mouse, bool light, const float* cam0, bool outlines,
               const std::string& hide, bool rulers, int bench, float scale, int tab0, sim::Fidelity fid) {
    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_WINDOW_RESIZABLE | FLAG_VSYNC_HINT | FLAG_WINDOW_HIGHDPI);
    InitWindow(1440, 900, "RackLift5 sim - controller + Jolt physics");
    g_font = {load_font("IBMPlexSans-Medium.ttf"), load_font("IBMPlexSans-SemiBold.ttf"), load_font("IBMPlexMono-Medium.ttf")};
    rlSetClipPlanes(0.02, 50.0);                        // the scene is ~1 m: a tight depth range keeps faces in order
    SetTargetFPS(bench > 0 ? 0 : 60);
    double t_sim = 0, t_draw = 0;
    int frames = 0;
    sim::Renderer renderer(rig, build, light);
    renderer.outlines = outlines;
    renderer.render_scale = scale;
    for (size_t b = 0; b < hide.size();) {
        size_t e = hide.find(',', b);
        renderer.hidden.insert(hide.substr(b, e == std::string::npos ? std::string::npos : e - b));
        b = e == std::string::npos ? hide.size() : e + 1;
    }
    sim::SimHal hal(rig, p, cfg, fid);
    control::Controller ctl(hal, cfg);
    ctl.home();
    ctl.run_demo_cycle(true);
    Orbit orbit;
    orbit.mirror = mirror_mouse;
    if (cam0) { orbit.yaw = cam0[0]; orbit.pitch = cam0[1]; orbit.dist = cam0[2]; orbit.target = {cam0[3], cam0[4], cam0[5]}; }
    double speed = 1.0, acc = 0;
    bool paused = false, ghost = true, units_cm = false, show_ruler = rulers;
    int sel_bay = 0, sel_shelf = 0, fps_cap = 60, tab = std::clamp(tab0, 0, 2);     // tab: 0 OPERATE, 1 DEVICES, 2 SETTINGS
    double sim_ms = 0;                                         // physics + controller time of the last frame              // operator panel: command target, frame-rate cap
    const sim::Ruler ruler = sim::Ruler::for_rack(rig);
    int physics_hz = p.physics_hz;                             // SETTINGS: 250 / 500 / 1000 Hz
    Rectangle panel{12, 12, 404, 876};

    while (!WindowShouldClose()) {
        const double dt = 1.0 / physics_hz;
        const auto st = ctl.status();
        const int bay = st.bay, other = (bay + 1) % rig.bays;
        // keys
        if (IsKeyPressed(KEY_A)) { ctl.stop(); ctl.run_demo_cycle(true); }
        for (int s = 0; s < 4; ++s) if (IsKeyPressed(KEY_ONE + s)) { sel_shelf = s; ctl.go_to(bay, s); }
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
            const double t0 = GetTime();
            if (bench > 0) acc = 1.0 / 60.0;                   // bench: always simulate one 60 fps frame of robot time
            for (int n = 0; acc >= dt && n < (shot.empty() ? 4000 : 1000000); ++n) { hal.tick(dt); ctl.step(); acc -= dt; }
            t_sim += GetTime() - t0;
            sim_ms = 1000.0 * (GetTime() - t0);
        }
        panel.height = float(GetScreenHeight() - 24);
        orbit.update(!CheckCollisionPointRec(GetMousePosition(), panel));
        const auto now = ctl.status();                  // after this frame's simulation (the HUD shows the present)

        sim::SceneState sc;
        sc.x = hal.x(); sc.z = hal.z(); sc.swivel = hal.swivel(); sc.fork = hal.fork(); sc.ghost_rack = ghost;
        for (int b = 0; b < rig.bays; ++b) { sc.crossing_deg.push_back(hal.crossing_deg(b)); sc.crossing_locked.push_back(hal.crossing_locked(b)); }
        hal.load_pose(sc.load_x, sc.load_y, sc.load_z);

        const double t_draw0 = GetTime();
        BeginDrawing();
        ClearBackground(Color{16, 21, 31, 255});
        const Camera3D cam = orbit.cam();
        renderer.prepare(sc);
        renderer.begin(cam, Color{16, 21, 31, 255});
        renderer.draw(sc, cam);
        if (show_ruler) { ruler.draw_grid(); ruler.draw_3d(); }
        renderer.end();
        if (show_ruler) ruler.draw_labels(cam, g_font.mono, units_cm);

        // ---- operator panel (ISA-101 style: grey, colour = state): header, tabs, 2D rack view at the bottom
        namespace HM = sim::hmi;
        const HM::Ui ui{g_font};
        const float PX = panel.x, PW = panel.width, IX = PX + 10, IW = PW - 20;
        const double uk = units_cm ? 0.1 : 1.0;
        auto nz = [](double v) { return std::abs(v) < 0.05 ? 0.0 : v; };   // no "-0.0" on the readouts
        const char* un = units_cm ? "cm" : "mm";
        const bool fault = now.mode == "fault";
        ui.panel(panel);
        float y = panel.y;
        DrawTextEx(g_font.bold, "RACKLIFT5", {IX + 4, y + 12}, 20, 1.5f, HM::TEXT);
        ui.label("ROBOT HMI  ·  SIMULATION", IX + 128, y + 18, 11, HM::DIM);
        const char* state = fault ? "FAULT" : paused ? "PAUSED" : now.mode == "idle" ? "IDLE" : "RUNNING";
        const Color state_c = fault ? HM::ALARM_C : paused ? HM::WARN_C : now.mode == "idle" ? HM::MUTED : HM::RUN_C;
        const bool blink = std::fmod(GetTime(), 1.0) < 0.55;
        ui.lamp({PX + PW - 22, y + 24}, 7, state_c, now.mode != "idle" && (!fault || blink));
        DrawTextEx(g_font.bold, state, {PX + PW - 34 - ui.text_width(g_font.bold, state, 13) - 1.5f * TextLength(state), y + 12}, 13, 1.5f, state_c);
        ui.value(TextFormat("T+%06.1f s", hal.now_s()), PX + PW - 110, y + 29, 11, HM::DIM);
        y += 50;
        if (fault) {
            if (ui.alarm({IX, y, IW, 56}, now.fault)) ctl.clear_fault();
            y += 62;
        }
        if (int t = ui.tabs({IX, y, IW, 30}, {"OPERATE", "DEVICES", "SETTINGS"}, tab); t >= 0) tab = t;
        y += 38;
        const float map_h = 250, map_y = panel.y + panel.height - map_h - 10;      // 2D rack view, always visible
        const float tw = (IW - 28) / 3, th = 44;
        auto tile3 = [&](float ty, int i, const char* n, const char* v, const char* u, Color c = HM::TEXT) {
            ui.readout({IX + 10 + i * (tw + 4), ty, tw, th}, n, v, u, c); };

        if (tab == 0) {                                                   // ---------------- OPERATE
            float by = ui.section({IX, y, IW, 76}, "STATUS");
            ui.label("TASK", IX + 10, by + 2, 11);   ui.value(now.task.empty() ? "-" : now.task.c_str(), IX + 60, by, 14);
            ui.label("STEP", IX + 10, by + 22, 11);  ui.value(now.step.empty() ? "-" : now.step.c_str(), IX + 60, by + 20, 14, HM::SELECT_C);
            ui.label(TextFormat("TASKS DONE  %d", now.tasks_done), IX + IW - 108, by + 2, 11);
            y += 84;
            by = ui.section({IX, y, IW, 132}, "POSITION");
            tile3(by, 0, "BAY", TextFormat("%d", now.bay), "");
            tile3(by, 1, "SHELF", now.shelf >= 0 ? TextFormat("%d", now.shelf + 1) : "--", "");
            tile3(by, 2, "LEGS", TextFormat("%.0f", hal.swivel()), "deg");
            tile3(by + th + 4, 0, "X", TextFormat("%.1f", nz(hal.x() * uk)), un);
            tile3(by + th + 4, 1, "Z", TextFormat("%.1f", nz(hal.z() * uk)), un);
            tile3(by + th + 4, 2, "FORK", TextFormat("%.1f", nz(std::max(0.0, hal.fork()) * uk)), un);
            y += 140;
            by = ui.section({IX, y, IW, 148}, "COMMAND");
            const float bw4 = (IW - 32) / 4;
            if (ui.button({IX + 10, by, bw4, 32}, "AUTO", HM::Kind::Go)) { ctl.stop(); ctl.run_demo_cycle(true); }
            if (ui.button({IX + 14 + bw4, by, bw4, 32}, paused ? "RESUME" : "PAUSE")) paused = !paused;
            if (ui.button({IX + 18 + 2 * bw4, by, bw4, 32}, "HOME")) ctl.home();
            if (ui.button({IX + 22 + 3 * bw4, by, bw4, 32}, "STOP", HM::Kind::Stop)) ctl.stop();
            ui.label("TARGET  BAY", IX + 10, by + 46, 11);
            if (int i = ui.segmented({IX + 92, by + 40, 70, 26}, {"0", "1"}, sel_bay); i >= 0) sel_bay = i;
            ui.label("SHELF", IX + 176, by + 46, 11);
            if (int i = ui.segmented({IX + 220, by + 40, IW - 230, 26}, {"1", "2", "3", "4"}, sel_shelf); i >= 0) sel_shelf = i;
            const float bw3 = (IW - 28) / 3;
            if (ui.button({IX + 10, by + 76, bw3, 32}, "GO TO", HM::Kind::Select)) ctl.go_to(sel_bay, sel_shelf);
            if (ui.button({IX + 14 + bw3, by + 76, bw3, 32}, "PICK", HM::Kind::Select)) ctl.pick(sel_bay, sel_shelf);
            if (ui.button({IX + 18 + 2 * bw3, by + 76, bw3, 32}, "PLACE", HM::Kind::Select)) ctl.place(sel_bay, sel_shelf);
        } else if (tab == 1) {                                            // ---------------- DEVICES
            using control::H1; using control::H2;
            const bool real = hal.fidelity() == sim::Fidelity::Realistic;
            ui.label(real ? "DEVICE MODEL  REALISTIC" : "DEVICE MODEL  IDEAL", IX + IW - 150, y - 2, 10, real ? HM::RUN_C : HM::MUTED);
            // drive motors: one row per worm-gear motor + the summed force bar
            float by = ui.section({IX, y + 10, IW, 150}, "DRIVE  ·  2x 370 WORM GEAR + ENCODER");
            const double fmax = hal.stall_force_total() * 1.1, force = std::abs(hal.drive_force());
            const Color fc = force > hal.stall_force_total() ? HM::ALARM_C : force > hal.rated_force_total() ? HM::WARN_C : HM::RUN_C;
            ui.label(TextFormat("%s   DUTY %+.0f %%   %.0f %s", hal.horizontal() ? "TRAVEL" : "CLIMB", hal.duty() * 100, hal.speed() * uk,
                                units_cm ? "cm/s" : "mm/s"), IX + 10, by, 11);
            ui.value(TextFormat("%.0f N", force), IX + IW - 70, by - 2, 14, fc);
            ui.bar({IX + 10, by + 18, IW - 20, 10}, force, fmax, {{hal.rated_force_total(), "RATED"}, {hal.stall_force_total(), "STALL"}}, fc);
            const float c1 = IX + 10, c2 = IX + 70, c3 = IX + 170, c4 = IX + 270;
            ui.label("MOTOR", c1, by + 48, 10, HM::DIM); ui.label("CURRENT", c2, by + 48, 10, HM::DIM);
            ui.label("TORQUE", c3, by + 48, 10, HM::DIM); ui.label("ENCODER", c4, by + 48, 10, HM::DIM);
            for (int i = 0; i < 2; ++i) {
                const auto leg = i == 0 ? H1 : H2;
                const auto& m = hal.motor(leg);
                const float ry = by + 62 + i * 20;
                const double stall_a = m.v_supply / (m.r_ohm * m.r_tol);
                ui.value(i == 0 ? "H1" : "H2", c1, ry, 13);
                ui.value(TextFormat("%.2f A", std::abs(m.current)), c2, ry, 13, std::abs(m.current) > 0.8 * stall_a ? HM::WARN_C : HM::TEXT);
                ui.value(TextFormat("%.2f Nm", m.torque), c3, ry, 13);
                ui.value(TextFormat("%ld", hal.drive_encoder(leg)), c4, ry, 13);
            }
            const double mis = std::abs(hal.drive_encoder(H1) - hal.drive_encoder(H2)) / hal.motor(H1).counts_per_mm(rig.climb_pinion_r);
            ui.label(TextFormat("H1 - H2 ENCODER DIFFERENCE  %.2f mm  (fault > %.1f)", mis, cfg.drive.encoder_mismatch_mm), IX + 10, by + 104, 10,
                     mis > 0.6 * cfg.drive.encoder_mismatch_mm ? HM::WARN_C : HM::DIM);
            y += 168;
            // servos: one per leg
            by = ui.section({IX, y, IW, 64}, "SWIVEL  ·  2x TD-8125MG  1:2");
            ui.label(TextFormat("COMMAND  %.0f deg", hal.swivel_cmd()), IX + 10, by, 11);
            for (int i = 0; i < 2; ++i) {
                const auto& v = hal.servo(i == 0 ? H1 : H2);
                ui.lamp({IX + 136 + i * 120.f, by + 7}, 4.5f, HM::WARN_C, v.moving());
                ui.value(TextFormat("%s %6.1f deg", i == 0 ? "H1" : "H2", nz(v.angle)), IX + 146 + i * 120.f, by, 13);
            }
            ui.label("amber = moving; hobby servos give no position feedback to the controller", IX + 10, by + 18, 10, HM::DIM);
            y += 72;
            // fork stepper
            by = ui.section({IX, y, IW, 86}, "FORK  ·  NEMA 17 + T8 + 1:2");
            const double sps = std::abs(hal.fork_step_rate());
            ui.label(TextFormat("STEPS %ld   %.0f steps/s   TINES %.1f %s", hal.fork_steps(), sps, nz(std::max(0.0, hal.fork()) * uk), un), IX + 10, by, 11);
            const double avail = hal.fork_force_available(), used = std::abs(hal.fork_force());
            ui.bar({IX + 10, by + 18, IW - 20, 10}, used, hal.fork_force_limit(), {{avail, "AVAILABLE"}}, used > 0.8 * avail ? HM::WARN_C : HM::RUN_C);
            const bool home = hal.fork_home_switch(), reach = hal.fork_max_switch();
            ui.lamp({IX + 18, by + 50}, 4.5f, HM::RUN_C, home);
            ui.label("HOME SWITCH", IX + 28, by + 43, 11, home ? HM::TEXT : HM::MUTED);
            ui.lamp({IX + IW / 2 + 10, by + 50}, 4.5f, HM::RUN_C, reach);
            ui.label("REACH SWITCH", IX + IW / 2 + 20, by + 43, 11, reach ? HM::TEXT : HM::MUTED);
            y += 94;
            // sensors
            by = ui.section({IX, y, IW, 92}, "SENSORS");
            for (int i = 0; i < 2; ++i) {
                const bool on = hal.crossing_hall(i == 0 ? H1 : H2);
                ui.lamp({IX + 18 + i * 120.f, by + 7}, 4.5f, HM::RUN_C, on);
                ui.label(TextFormat("HALL %s %s", i == 0 ? "H1" : "H2", on ? "ON" : "off"), IX + 28 + i * 120.f, by, 11, on ? HM::TEXT : HM::MUTED);
            }
            const auto& lc = hal.load_cell();
            ui.label("LOAD CELL", IX + 10, by + 22, 11);
            ui.value(TextFormat("%.1f g", lc.value_g), IX + 90, by + 20, 13, hal.carrying() ? HM::WARN_C : HM::TEXT);
            ui.label(TextFormat("HX711 %ld cnt  %.0f Hz", lc.raw, real ? lc.rate_hz : 0.0), IX + IW / 2 + 10, by + 22, 10, HM::DIM);
            for (int b = 0; b < rig.bays; ++b) {
                const bool lk = hal.crossing_locked(b);
                ui.lamp({IX + 18 + b * 120.f, by + 51}, 4.5f, lk ? HM::ALARM_C : HM::RUN_C, true);
                ui.label(TextFormat("BAY %d %s", b, lk ? "LOCKED" : "OPEN"), IX + 28 + b * 120.f, by + 44, 11, HM::TEXT);
            }
            if (!hal.faults().empty()) { ui.lamp({IX + 258, by + 51}, 4.5f, HM::WARN_C, true); ui.label("RACK WARN", IX + 268, by + 44, 11, HM::WARN_C); }
        } else {                                                          // ---------------- SETTINGS
            float by = ui.section({IX, y, IW, 96}, "DISPLAY");
            const float t3 = (IW - 28) / 3;
            auto tog = [&](int i, int row, const char* n, bool v) { return ui.toggle({IX + 10 + i * (t3 + 4), by + row * 28.f, t3, 24}, n, v); };
            if (tog(0, 0, "GHOST RACKS", ghost)) ghost = !ghost;
            if (tog(1, 0, "GRID + RULER", show_ruler)) show_ruler = !show_ruler;
            if (tog(2, 0, "UNITS CM", units_cm)) units_cm = !units_cm;
            if (tog(0, 1, "OUTLINES", renderer.outlines)) renderer.outlines = !renderer.outlines;
            if (tog(1, 1, "TEXTURES", renderer.textures)) renderer.textures = !renderer.textures;
            if (tog(2, 1, "MIRROR MOUSE", orbit.mirror)) orbit.mirror = !orbit.mirror;
            y += 104;
            by = ui.section({IX, y, IW, 218}, "PERFORMANCE  ·  SIMULATION");
            const float lw = 90, sw = IW - 20 - lw;
            ui.label("3D RESOLUTION", IX + 10, by + 6, 11);
            const int si = renderer.render_scale > 0.9f ? 0 : renderer.render_scale > 0.6f ? 1 : 2;
            if (int i = ui.segmented({IX + 10 + lw, by, sw, 24}, {"100 %", "75 %", "50 %"}, si); i >= 0) renderer.render_scale = i == 0 ? 1.0f : i == 1 ? 0.75f : 0.5f;
            ui.label("DETAIL", IX + 10, by + 36, 11);
            if (int i = ui.segmented({IX + 10 + lw, by + 30, sw, 24}, {"FULL", "LIGHT"}, renderer.light() ? 1 : 0); i >= 0) renderer.set_light(i == 1);
            ui.label("FPS CAP", IX + 10, by + 66, 11);
            if (int i = ui.segmented({IX + 10 + lw, by + 60, sw, 24}, {"60", "30"}, fps_cap == 60 ? 0 : 1); i >= 0) { fps_cap = i == 0 ? 60 : 30; SetTargetFPS(fps_cap); }
            ui.label("DEVICE MODEL", IX + 10, by + 126, 11);
            if (int i = ui.segmented({IX + 10 + lw, by + 120, sw, 24}, {"IDEAL", "REALISTIC"}, hal.fidelity() == sim::Fidelity::Realistic ? 1 : 0); i >= 0)
                hal.set_fidelity(i == 1 ? sim::Fidelity::Realistic : sim::Fidelity::Ideal);
            ui.label("PHYSICS RATE", IX + 10, by + 156, 11);
            const int pr = physics_hz <= 250 ? 0 : physics_hz <= 500 ? 1 : 2;
            if (int i = ui.segmented({IX + 10 + lw, by + 150, sw, 24}, {"250 Hz", "500 Hz", "1000 Hz"}, pr); i >= 0) physics_hz = i == 0 ? 250 : i == 1 ? 500 : 1000;
            ui.label("SIM SPEED", IX + 10, by + 96, 11);
            const int sp = speed <= 0.3 ? 0 : speed <= 0.6 ? 1 : speed <= 1.5 ? 2 : speed <= 3 ? 3 : 4;
            if (int i = ui.segmented({IX + 10 + lw, by + 90, sw, 24}, {"1/4", "1/2", "1", "2", "4"}, sp); i >= 0) speed = std::pow(2.0, i - 2);
            ui.label(TextFormat("%d fps   ·   physics + controller %.2f ms of a %.1f ms frame", GetFPS(), sim_ms, 1000.0 / std::max(1, GetFPS())), IX + 10, by + 182, 10, HM::DIM);
            y += 226;
            ui.label("left-drag orbit  ·  right / Shift-drag pan  ·  wheel zoom", IX + 4, y, 11, HM::DIM);
        }
        draw_rack_map({IX, map_y, IW, map_h}, rig, hal);
        const bool take = !shot.empty() && hal.now_s() >= shot_at - dt;
        if (take) {                                     // read the frame before the buffer swap (macOS clears it)
            rlDrawRenderBatchActive();                  // flush the batched 2D HUD first
            Image img = LoadImageFromScreen();
            ExportImage(img, shot.c_str());
            UnloadImage(img);
        }
        EndDrawing();
        t_draw += GetTime() - t_draw0;
        if (take) break;
        if (bench > 0 && ++frames >= bench) {
            std::printf("%d frames: simulation %.3f ms/frame (physics + controller, %d steps), drawing %.2f ms/frame -> %.0f fps possible\n",
                        frames, 1000 * t_sim / frames, int(p.physics_hz / 60), 1000 * t_draw / frames, frames / (t_sim + t_draw));
            break;
        }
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
        const sim::Fidelity fid = a.realistic ? sim::Fidelity::Realistic : sim::Fidelity::Ideal;
        if (a.headless) return run_headless(rig, p, cfg, a.cycles, fid);
        SetTraceLogLevel(LOG_WARNING);
        return run_window(rig, p, cfg, a.build, a.shot, a.shot_at, a.mirror_mouse, a.light, a.has_cam ? a.cam : nullptr, a.outlines, a.hide, a.rulers, a.bench, a.scale, a.tab, fid);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "racklift_sim: %s\n", e.what());
        return 2;
    }
}
