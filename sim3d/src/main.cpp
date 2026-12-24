// racklift_sim - the RackLift5 robot in its rack: real controller + Jolt physics + raylib.
//
//   xmake run racklift_sim                        window: watch the controller run the robot, start tasks
//   xmake run racklift_sim --headless             run the demo cycle, print the feasibility report (exit 1 = FAIL)
//   options: --payload KG   --cycles N   --no-self-lock   --mirror-mouse   --light (light models)   --rig PATH   --config PATH
//            --screenshot FILE.png --at SECONDS   (window: run to that sim time, save the frame, exit)
//            --cam YAW,PITCH,DIST,TX,TY,TZ        (start camera: radians, metres; e.g. for documentation shots)
//            --hover X,Y          (pretend the mouse is at this window point: screenshots of the hover label)
//   diagnostics (docs/plans/calibration-diagnostics.md):
//            --assembly-seed N   build the robot as if freshly assembled: random wiring, servo horns, sensor offsets
//                                (config/robot.json "assembly_spread"); without it the robot is exactly as designed
//            --self-test         power-on self-test first      --calibrate   CALIBRATE first (then the demo)
//            --diag              headless: self-test -> CALIBRATE -> self-test, print the report, no demo (exit 1 = fault)
//            --power             headless: demo cycles with the body board's battery, converters, servo current and chip heat
//                                (config/robot.json "power")   --minutes M (default: 1 cycle; 0 = until the battery is empty)
//                                --jam H1|both (blocks that swivel at 40 deg on the 3rd one)   --charge 0..1   --trace FILE.csv
//            the report (schema racklift5.diag/1) is written to sim/build/diag/report.json: the dashboard's DIAGNOSTICS
//            page reads it. In the window the robot runs self-test + CALIBRATE by itself when --assembly-seed is given.
//
// Window controls (like the dashboard): left-drag orbit, right-drag or Shift+left-drag pan, wheel zoom, M mirror orbit.  A auto cycle (loop) · 1-4 go to shelf on this bay ·
// B other bay · P pick here · L place here · H home · S stop · C clear fault · G ghost racks · +/- sim speed · Space pause
// U mm / cm · R rulers on / off · F floor grid on / off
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

Vector2 g_hover_override{-1, -1};      // --hover X,Y: pretend the mouse is there (screenshots of the hover label)

struct Args {
    bool headless = false, no_self_lock = false, mirror_mouse = false, light = false, rulers = true, grid = true, realistic = true;
    double payload = -1, shot_at = 8.0;
    float cam[6] = {0, 0, 0, 0, 0, 0};
    std::string hide;
    int bench = 0;
    float scale = 0.75f;
    int tab = 0;                                    // 3D render scale (75 %: smooth on high-DPI screens)
    bool has_cam = false;
    std::string shot;
    int cycles = 1;
    long seed = -1;                                 // --assembly-seed
    bool self_test = false, calibrate = false, diag = false;
    bool power = false;                             // --power and its options
    double minutes = -1, charge = -1;
    std::string jam, trace;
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
        else if (is("--tab") && i + 1 < argc) a.tab = std::atoi(argv[++i]);      // start tab: 0 OPERATE, 1 DEVICES, 2 DIAG, 3 SETTINGS
        else if (is("--scale") && i + 1 < argc) a.scale = float(std::atof(argv[++i]));   // 3D render scale (0.25 .. 1)
        else if (is("--no-rulers")) a.rulers = false;
        else if (is("--no-grid")) a.grid = false;
        else if (is("--bench") && i + 1 < argc) a.bench = std::atoi(argv[++i]);   // time N frames: simulation vs drawing
        else if (is("--hide") && i + 1 < argc) a.hide = argv[++i];      // comma-separated part keys
        else if (is("--payload") && i + 1 < argc) a.payload = std::atof(argv[++i]);
        else if (is("--cycles") && i + 1 < argc) a.cycles = std::atoi(argv[++i]);
        else if (is("--assembly-seed") && i + 1 < argc) a.seed = std::atol(argv[++i]);
        else if (is("--hover") && i + 1 < argc) std::sscanf(argv[++i], "%f,%f", &g_hover_override.x, &g_hover_override.y);
        else if (is("--self-test")) a.self_test = true;
        else if (is("--calibrate")) a.calibrate = true;
        else if (is("--diag")) a.diag = true;
        else if (is("--power")) a.power = true;
        else if (is("--minutes") && i + 1 < argc) a.minutes = std::atof(argv[++i]);
        else if (is("--charge") && i + 1 < argc) a.charge = std::atof(argv[++i]);
        else if (is("--jam") && i + 1 < argc) a.jam = argv[++i];
        else if (is("--trace") && i + 1 < argc) a.trace = argv[++i];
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
struct Session { bool self_test = false, calibrate = false; std::string report; };   // what runs before the demo

// run the controller until it is idle, faulted or out of time; returns the sim time used
double run_until_idle(sim::SimHal& hal, control::Controller& ctl, double dt, double limit) {
    double t = 0;
    while (t < limit) {
        hal.tick(dt);
        ctl.step();
        t += dt;
        if (ctl.idle() || ctl.status().mode == "fault") break;
    }
    return t;
}

int run_headless(const sim::Rig& rig, const sim::RobotParams& p, const control::Config& cfg, int cycles, sim::Fidelity fid,
                 const sim::Assembly& as, const Session& ses) {
    sim::SimHal hal(rig, p, cfg, fid, as);
    control::Controller ctl(hal, cfg);
    const double dt = 1.0 / p.physics_hz;
    if (ses.self_test) ctl.self_test();
    if (ses.calibrate) ctl.calibrate();
    if (ses.self_test || ses.calibrate) {
        run_until_idle(hal, ctl, dt, 300.0);
        std::printf("%s\n", sim::diag_text(ctl, p, hal).c_str());
        if (ctl.status().mode == "fault") std::printf("controller fault before the demo: %s\n\n", ctl.status().fault.c_str());
    }
    ctl.home();
    for (int i = 0; i < cycles; ++i) ctl.run_demo_cycle(false);
    const int expected = 1 + 4 * cycles + int(ses.self_test) + int(ses.calibrate);
    const double t = run_until_idle(hal, ctl, dt, 120.0 * cycles + 30.0);
    if (!ses.report.empty()) sim::write_file(ses.report, sim::diag_json(ctl, p, hal, "racklift_sim --headless"));
    const auto st = ctl.status();
    std::printf("RackLift5 feasibility run: demo cycle x%d (pick bay 0 shelf 1 -> place bay 1 shelf 2 -> back)\n", cycles);
    std::printf("  robot %.2f kg (CAD estimate) + payload %.2f kg; drives: 2x %.2f N.m stall, %.0f rpm; self-locking: %s; devices: %s\n\n",
                rig.robot_kg, p.payload_kg, p.drive_stall_nm, p.drive_rpm, p.self_locking ? "yes" : "no",
                fid == sim::Fidelity::Realistic ? "REALISTIC" : "IDEAL");
    const sim::Report r = sim::make_report(rig, p, hal, st, t, expected);
    std::printf("%s", r.text().c_str());
    return r.level >= 2 ? 1 : 0;
}

// headless electrical run: demo cycles back to back (no pause between jobs: the hardest use) with the body board's power model
int run_power(const sim::Rig& rig, sim::RobotParams p, const control::Config& cfg, const Args& a) {
    p.power.on = true;
    if (a.charge >= 0) p.power.start_soc = a.charge;
    sim::SimHal hal(rig, p, cfg, sim::Fidelity::Realistic);
    control::Controller ctl(hal, cfg);
    const sim::PowerSystem& w = hal.power();
    using PS = sim::PowerSystem;
    const double dt = 1.0 / p.physics_hz, limit = a.minutes < 0 ? 150 : a.minutes == 0 ? 24 * 3600.0 : a.minutes * 60;
    std::FILE* tr = a.trace.empty() ? nullptr : std::fopen(a.trace.c_str(), "w");
    if (tr) std::fprintf(tr, "t,vbat,ibat,v6,i6,servo1_a,servo2_a,charge,buck6_c,d2_c,drv1_c,drv2_c,tmc_c,ldo_c,board_c,motor1_c,motor2_c,step\n");
    const double bucket = limit > 600 ? 1.0 : 0.02;
    double next = 0, b_v = 99, b_i = 0, b_6 = 99, b_i6 = 0, b_s[2] = {0, 0}, motor_max = 0, end_t = -1, first_wh = 0, first_t = 0;
    std::string at_i, at_v6, at_v;
    int cycles = 0, seen = 0, last_sw = 0;
    ctl.home();
    ctl.run_demo_cycle(false);
    while (hal.now_s() < limit) {
        const double i0 = w.ibat_max, v0 = w.v6_min, b0 = w.vbat_min;
        const int sw = hal.metrics().swivels;                    // the 3rd turn to 90 deg is the one that jams
        if (!a.jam.empty() && sw != last_sw) last_sw = sw;
        if (!a.jam.empty() && sw >= 4) { hal.jam_servo(control::H1, 40.0); if (a.jam == "both") hal.jam_servo(control::H2, 40.0); }
        hal.tick(dt);
        const auto st = ctl.status();
        const std::string what = st.task + ": " + st.step;
        if (w.ibat_max > i0) at_i = what;
        if (w.v6_min < v0) at_v6 = what;
        if (w.vbat_min < b0) at_v = what;
        ctl.step();
        b_v = std::min(b_v, w.vbat()); b_i = std::max(b_i, w.ibat()); b_6 = std::min(b_6, w.v6()); b_i6 = std::max(b_i6, w.i6());
        for (int k = 0; k < 2; ++k) { b_s[k] = std::max(b_s[k], w.servo_a(k)); motor_max = std::max(motor_max, hal.sim_motor_temp_c(k ? control::H2 : control::H1)); }
        if (tr && hal.now_s() >= next) {
            std::fprintf(tr, "%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.4f", hal.now_s(), b_v, b_i, b_6, b_i6, b_s[0], b_s[1], w.soc());
            for (int c = 0; c < PS::CHIPS; ++c) std::fprintf(tr, ",%.1f", w.chip_c(c));
            std::fprintf(tr, ",%.1f,%.1f,%.1f,\"%s\"\n", w.board_c(), hal.sim_motor_temp_c(control::H1), hal.sim_motor_temp_c(control::H2), what.c_str());
            next = hal.now_s() + bucket; b_v = b_6 = 99; b_i = b_i6 = b_s[0] = b_s[1] = 0;
        }
        if (w.cut_off()) break;
        if (st.mode == "fault") { if (end_t < 0) end_t = hal.now_s(); if (hal.now_s() - end_t > 60) break; }   // a minute after the fault
        else if (ctl.idle()) {
            ++cycles;
            if (!seen++) { first_wh = w.used_wh(); first_t = hal.now_s(); }
            if (ctl.low_battery()) break;                        // parked itself
            if (a.minutes < 0 && a.jam.empty()) break;
            ctl.run_demo_cycle(false);
        }
    }
    if (tr) std::fclose(tr);
    const auto st = ctl.status();
    std::printf("RackLift5 power run: %.1f min of non-stop work, %d cycles (4 jobs each)%s\n", hal.now_s() / 60, cycles, a.jam.empty() ? "" : ("; swivel jammed: " + a.jam).c_str());
    std::printf("  ended: %s\n", w.cut_off() ? ("battery empty: the BMS cut the power during " + st.task + ": " + ctl.status().step).c_str() : ctl.low_battery() ? "battery low: the robot parked itself (PWR-602)" : st.mode == "fault" ? st.fault.c_str() : "time / job done");
    std::printf("  battery       lowest %.2f V at %.1f s (%s)\n", w.vbat_min, w.t_vbat_min, at_v.c_str());
    std::printf("  battery       highest %.2f A at %.1f s (%s)\n", w.ibat_max, w.t_ibat_max, at_i.c_str());
    std::printf("  6 V supply    lowest %.2f V at %.1f s (%s); at a servo plug %.2f V; highest %.2f A\n", w.v6_min, w.t_v6_min, at_v6.c_str(), w.servo_v_min, w.i6_max);
    std::printf("  used          %.2f Wh, charge left %.0f %%, average %.1f W; one cycle %.0f s, %.3f Wh\n", w.used_wh(), 100 * w.soc(), w.used_wh() * 3600 / hal.now_s(), first_t, first_wh);
    for (int c = 0; c < PS::CHIPS; ++c) std::printf("  %-16s hottest %5.1f C, now %5.1f C (limit %.0f)\n", PS::chip_name(c), w.chip_max[c], w.chip_c(c), PS::chip_limit_c(c));
    std::printf("  board         now %.1f C;  drive motors hottest %.1f C;  motor current peak %.2f / %.2f A\n", w.board_c(), motor_max, hal.metrics().motor_current_max_a[0], hal.metrics().motor_current_max_a[1]);
    std::printf("  jobs done     %d;  rack faults: %s\n", st.tasks_done, hal.faults().empty() ? "none" : hal.faults().front().c_str());
    return st.mode == "fault" && a.jam.empty() ? 1 : 0;
}

// headless diagnostic session, like plugging the laptop into a freshly built robot: self-test, CALIBRATE, self-test
int run_diag(const sim::Rig& rig, const sim::RobotParams& p, const control::Config& cfg, sim::Fidelity fid, const sim::Assembly& as,
             const std::string& report) {
    sim::SimHal hal(rig, p, cfg, fid, as);
    control::Controller ctl(hal, cfg);
    const double dt = 1.0 / p.physics_hz;
    ctl.self_test();
    ctl.calibrate();
    run_until_idle(hal, ctl, dt, 300.0);
    if (ctl.status().mode != "fault") {                  // power-on self-test again, now on the calibrated values
        ctl.clear_fault();
        ctl.self_test();
        run_until_idle(hal, ctl, dt, 30.0);
    }
    std::printf("RackLift5 diagnostic session (%s devices, %.1f s robot time)\n\n%s", fid == sim::Fidelity::Realistic ? "REALISTIC" : "IDEAL",
                hal.now_s(), sim::diag_text(ctl, p, hal).c_str());
    const bool wrote = sim::write_file(report, sim::diag_json(ctl, p, hal, "racklift_sim --diag"));
    std::printf("\nreport: %s%s\n", report.c_str(), wrote ? "" : " (could not write)");
    bool all_ok = ctl.status().mode != "fault" && ctl.calibration().valid;
    for (const auto& c : sim::calibration_truth(p, cfg, hal, ctl.calibration())) all_ok = all_ok && c.ok();
    std::printf("=> %s\n", all_ok ? "PASS: calibrated, no active fault, every value within tolerance of the true assembly"
                                   : ctl.status().mode == "fault" ? ("FAIL: " + ctl.status().fault).c_str() : "FAIL: see OFF / FAIL lines");
    return all_ok ? 0 : 1;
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

// the rack seen from the front, to scale (world mm, x along the rails, z up): rack frame and shelves, both horizontal
// rails, the vertical rails, the 4 crossing turntables (angle + deadbolt ring), the robot's column with the H1 / H2 legs
// (swivel shown), its forklift and load, the COMMAND target (dashed) and the route to it. Click a shelf to target it.
void draw_rack_map(Rectangle area, const sim::Rig& rig, const sim::SimHal& hal, int& sel_bay, int& sel_shelf) {
    namespace H = sim::hmi;
    const H::Ui ui{g_font};
    const float body_y = ui.section(area, "RACK  ·  FRONT VIEW  (to scale)");
    // geometry from the CAD (robot frame at pose 0): load / tines window, deck, column, rack frame
    constexpr double LOAD_X0 = 110, LOAD_X1 = 250, LOAD_H = 80, LOAD_Z0 = 183.6;     // ref_load bounds
    constexpr double DECK_X0 = 90, DECK_X1 = 270, DECK_Z0 = 168, DECK_Z1 = 200;     // compartment deck
    constexpr double COL_Z0 = 74, COL_Z1 = 350, RACK_X0 = -88, RACK_X1 = 668, RACK_Z1 = 1000, RAIL_TOP = 1080;
    const double wx0 = -190, wx1 = 718, wz0 = 0, wz1 = RAIL_TOP + 20;
    const float pad_l = 34, pad_b = 18;
    const Rectangle plot{area.x + pad_l, body_y + 4, area.width - pad_l - 10, area.y + area.height - body_y - 4 - pad_b - 6};
    const float k = float(std::min(plot.width / (wx1 - wx0), plot.height / (wz1 - wz0)));
    const float ox = plot.x + (plot.width - float(wx1 - wx0) * k) / 2;
    auto X = [&](double x) { return ox + float(x - wx0) * k; };
    auto Z = [&](double z) { return plot.y + plot.height - float(z - wz0) * k; };
    auto rect = [&](double x0, double z0, double x1, double z1) { return Rectangle{X(x0), Z(z1), (X(x1) - X(x0)), (Z(z0) - Z(z1))}; };
    const Color frame{70, 78, 90, 255}, rail{120, 130, 145, 255}, shelf_c{92, 100, 112, 255};
    // height scale
    for (int zt = 0; zt <= 1000; zt += 100) {
        DrawLineEx({plot.x - 4, Z(zt)}, {plot.x, Z(zt)}, 1, H::DIM);
        if (zt % 200 == 0) DrawTextEx(g_font.mono, TextFormat("%d", zt), {area.x + 4, Z(zt) - 6}, 10, 0, H::DIM);
    }
    // rack frame (posts) and shelves
    const double bay_w = (RACK_X1 - RACK_X0) / rig.bays;
    for (int i = 0; i <= rig.bays; ++i) DrawLineEx({X(RACK_X0 + i * bay_w), Z(0)}, {X(RACK_X0 + i * bay_w), Z(RACK_Z1)}, 2, frame);
    DrawLineEx({X(RACK_X0), Z(RACK_Z1)}, {X(RACK_X1), Z(RACK_Z1)}, 2, frame);
    const Vector2 mouse = GetMousePosition();
    for (int b = 0; b < rig.bays; ++b) {
        const double bx = rig.bay_pitch * b;
        for (size_t s = 0; s < rig.shelves_z.size(); ++s) {
            const double sz = rig.shelves_z[s] + LOAD_Z0;                              // shelf top = load bottom
            const Rectangle cell = rect(bx + LOAD_X0 - 30, sz, bx + LOAD_X1 + 30, sz + LOAD_H + 20);
            const bool hov = CheckCollisionPointRec(mouse, cell);
            if (hov) DrawRectangleRec(cell, Fade(H::SELECT_C, 0.12f));
            if (hov && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) { sel_bay = b; sel_shelf = int(s); }
            DrawLineEx({X(bx + LOAD_X0 - 40), Z(sz)}, {X(bx + LOAD_X1 + 40), Z(sz)}, 3, shelf_c);
            DrawTextEx(g_font.mono, TextFormat("S%d", int(s) + 1), {X(bx + LOAD_X1 + 46), Z(sz) - 11}, 10, 0, H::MUTED);
            if (b == sel_bay && int(s) == sel_shelf) {                                // COMMAND target: dashed outline
                const Rectangle t = rect(bx + LOAD_X0 - 6, sz, bx + LOAD_X1 + 6, sz + LOAD_H + 6);
                for (float d = 0; d < t.width; d += 8) {
                    DrawLineEx({t.x + d, t.y}, {t.x + std::min(d + 4, t.width), t.y}, 1.5f, H::SELECT_C);
                    DrawLineEx({t.x + d, t.y + t.height}, {t.x + std::min(d + 4, t.width), t.y + t.height}, 1.5f, H::SELECT_C);
                }
                for (float d = 0; d < t.height; d += 8) {
                    DrawLineEx({t.x, t.y + d}, {t.x, t.y + std::min(d + 4, t.height)}, 1.5f, H::SELECT_C);
                    DrawLineEx({t.x + t.width, t.y + d}, {t.x + t.width, t.y + std::min(d + 4, t.height)}, 1.5f, H::SELECT_C);
                }
            }
        }
        DrawTextEx(g_font.bold, TextFormat("BAY %d", b), {X(bx) - 16, plot.y + plot.height + 5}, 10, 1, H::MUTED);
    }
    // rails: two horizontal, one vertical per bay
    for (double rz : {rig.rail_z_lower, rig.rail_z_upper}) DrawLineEx({X(wx0 + 10), Z(rz)}, {X(wx1 - 10), Z(rz)}, 3, rail);
    for (int b = 0; b < rig.bays; ++b) DrawLineEx({X(rig.bay_pitch * b), Z(rig.rail_z_lower)}, {X(rig.bay_pitch * b), Z(RAIL_TOP)}, 3, rail);
    // route to the target (fork position: down to the crossings, across, up)
    const double rx = hal.x(), rz = hal.z();
    const double fx = (LOAD_X0 + LOAD_X1) / 2, fz = LOAD_Z0 + LOAD_H / 2;
    const double tx = rig.bay_pitch * sel_bay, tz = rig.shelves_z[sel_shelf];
    std::vector<Vector2> route{{X(rx + fx), Z(rz + fz)}};
    if (std::abs(tx - rx) > 1.0) { route.push_back({X(rx + fx), Z(fz)}); route.push_back({X(tx + fx), Z(fz)}); }
    route.push_back({X(tx + fx), Z(tz + fz)});
    for (size_t i = 1; i < route.size(); ++i) {
        const Vector2 a = route[i - 1], c = route[i];
        const float len = Vector2Distance(a, c);
        for (float d = 0; d < len; d += 6) DrawLineEx(Vector2Lerp(a, c, d / len), Vector2Lerp(a, c, std::min(d + 3, len) / len), 1.5f, Fade(H::SELECT_C, 0.8f));
    }
    // crossing turntables: angle line + deadbolt ring
    for (int b = 0; b < rig.bays; ++b) {
        const bool lk = hal.crossing_locked(b);
        const double a = hal.crossing_deg(b) * DEG2RAD;
        for (double cz : {rig.rail_z_lower, rig.rail_z_upper}) {
            const Vector2 c{X(rig.bay_pitch * b), Z(cz)};
            const float r = 26 * k + 2;
            DrawCircleV(c, r, H::TILE);
            DrawRing(c, r, r + 2.5f, 0, 360, 24, lk ? H::ALARM_C : H::RUN_C);
            const Vector2 d{float(std::sin(a)) * r, float(std::cos(a)) * r};          // 0 deg = along the vertical rail
            DrawLineEx({c.x - d.x, c.y - d.y}, {c.x + d.x, c.y + d.y}, 2, H::TEXT);
        }
    }
    // the robot: column, H1 / H2 legs (swivel), forklift deck, tines and load
    const Color robot_c{46, 142, 230, 255};
    DrawRectangleRec(rect(rx - 20, rz + COL_Z0, rx + 20, rz + COL_Z1), Fade(robot_c, 0.9f));
    DrawRectangleLinesEx(rect(rx - 20, rz + COL_Z0, rx + 20, rz + COL_Z1), 1, robot_c);
    DrawRectangleRec(rect(rx + DECK_X0, rz + DECK_Z0, rx + DECK_X1, rz + DECK_Z1), Fade(Color{38, 166, 154, 255}, 0.8f));
    const double sw = hal.swivel() * DEG2RAD;
    for (double hz : {rig.rail_z_lower, rig.rail_z_upper}) {
        const Vector2 c{X(rx), Z(rz + hz)};
        const float r = 22 * k + 2;
        DrawCircleV(c, r, robot_c);
        const Vector2 d{float(std::sin(sw)) * (r + 4), float(std::cos(sw)) * (r + 4)};
        DrawLineEx({c.x - d.x, c.y - d.y}, {c.x + d.x, c.y + d.y}, 2.5f, WHITE);      // pod direction
        DrawTextEx(g_font.bold, hz > rig.rail_z_lower + 1 ? "H1" : "H2", {c.x - (26 * k + 2) - 18, c.y - 5}, 9, 0, H::TEXT);   // clear of a turntable
    }
    const float fork_frac = float(std::clamp(hal.fork() / rig.fork_reach, 0.0, 1.0));   // fork reach (into the rack) as a gauge
    const Rectangle tines = rect(rx + DECK_X0, rz + DECK_Z1 - 6, rx + DECK_X1, rz + DECK_Z1);
    DrawRectangleRec(tines, H::TILE);
    DrawRectangleRec({tines.x, tines.y, tines.width * fork_frac, tines.height}, Color{249, 115, 22, 255});
    double lx, ly, lz;
    hal.load_pose(lx, ly, lz);
    const Rectangle load = rect(lx + LOAD_X0, lz + LOAD_Z0 + 3.6, lx + LOAD_X1, lz + LOAD_Z0 + 3.6 + LOAD_H);
    DrawRectangleRec(load, Fade(Color{234, 179, 8, 255}, hal.carrying() ? 0.95f : 0.75f));
    DrawRectangleLinesEx(load, hal.carrying() ? 2 : 1, hal.carrying() ? WHITE : Color{161, 120, 6, 255});
    // legend
    const float ly0 = area.y + 26;
    ui.label(TextFormat("x %.0f  z %.0f mm   fork %.0f%%", rx, rz, fork_frac * 100), area.x + area.width - 150, ly0, 10, H::MUTED);
    ui.label("click a shelf to target it", area.x + 10, ly0, 10, H::DIM);
}

int run_window(const sim::Rig& rig, const sim::RobotParams& p, const control::Config& cfg, const std::string& build,
               const std::string& shot, double shot_at, bool mirror_mouse, bool light, const float* cam0,
               const std::string& hide, bool rulers, bool grid, int bench, float scale, int tab0, sim::Fidelity fid,
               const sim::Assembly& as, const Session& ses) {
    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_WINDOW_RESIZABLE | FLAG_VSYNC_HINT | FLAG_WINDOW_HIGHDPI);
    InitWindow(1440, 900, "RackLift5 sim - controller + Jolt physics");
    g_font = {load_font("IBMPlexSans-Medium.ttf"), load_font("IBMPlexSans-SemiBold.ttf"), load_font("IBMPlexMono-Medium.ttf")};
    rlSetClipPlanes(0.02, 50.0);                        // the scene is ~1 m: a tight depth range keeps faces in order
    SetTargetFPS(bench > 0 ? 0 : 60);
    double t_sim = 0, t_draw = 0;
    int frames = 0;
    sim::Renderer renderer(rig, build, light);
    renderer.render_scale = scale;
    for (size_t b = 0; b < hide.size();) {
        size_t e = hide.find(',', b);
        renderer.hidden.insert(hide.substr(b, e == std::string::npos ? std::string::npos : e - b));
        b = e == std::string::npos ? hide.size() : e + 1;
    }
    sim::SimHal hal(rig, p, cfg, fid, as);
    control::Controller ctl(hal, cfg);
    if (ses.self_test) ctl.self_test();                 // a freshly assembled robot checks and calibrates itself first
    if (ses.calibrate) ctl.calibrate();
    ctl.home();
    ctl.run_demo_cycle(true);
    int report_ver = -1;
    sim::PickHit hover;                                        // part under the mouse (hover label)
    bool hovering = false;
    Vector2 hover_at{-1, -1};
    double hover_t = 0;
    double report_t = -1;
    Orbit orbit;
    orbit.mirror = mirror_mouse;
    if (cam0) { orbit.yaw = cam0[0]; orbit.pitch = cam0[1]; orbit.dist = cam0[2]; orbit.target = {cam0[3], cam0[4], cam0[5]}; }
    double speed = 1.0, acc = 0;
    bool paused = false, ghost = true, units_cm = false, show_rulers = rulers, show_grid = grid;
    int sel_bay = 0, sel_shelf = 0, fps_cap = 60, tab = std::clamp(tab0, 0, 3);     // tab: 0 OPERATE, 1 DEVICES, 2 DIAG, 3 SETTINGS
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
        if (IsKeyPressed(KEY_R)) show_rulers = !show_rulers;
        if (IsKeyPressed(KEY_F)) show_grid = !show_grid;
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
        // diagnostics report for the dashboard: rewritten when its content changes (at most once a second)
        if (!ses.report.empty() && ctl.report_version() != report_ver && hal.now_s() - report_t >= 1.0) {
            sim::write_file(ses.report, sim::diag_json(ctl, p, hal, "racklift_sim"));
            report_ver = ctl.report_version();
            report_t = hal.now_s();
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
        // hover label: which part is under the mouse (not over the panel, no button held, at most every 60 ms)
        {
            const bool forced = g_hover_override.x >= 0;
            const Vector2 mp = forced ? g_hover_override : GetMousePosition();
            const bool free = forced || !CheckCollisionPointRec(mp, panel) && !IsMouseButtonDown(MOUSE_BUTTON_LEFT) &&
                              !IsMouseButtonDown(MOUSE_BUTTON_RIGHT) && !IsMouseButtonDown(MOUSE_BUTTON_MIDDLE) && IsCursorOnScreen();
            if (!free) { hovering = false; renderer.highlight_key.clear(); }
            else if ((mp.x != hover_at.x || mp.y != hover_at.y) && GetTime() - hover_t > 0.06) {
                hovering = renderer.pick(cam, mp, hover, ghost);
                renderer.highlight_key = hovering ? hover.key : "";
                renderer.highlight_where = hovering ? hover.where : "";
                hover_at = mp;
                hover_t = GetTime();
            }
        }
        renderer.begin(cam, Color{16, 21, 31, 255});
        renderer.draw(sc, cam);
        if (show_grid) ruler.draw_grid();
        if (show_rulers) ruler.draw_3d();
        renderer.end();
        if (show_rulers) ruler.draw_labels(cam, g_font.mono, units_cm);
        if (hovering) {                                        // part name next to the cursor (same names as the web view)
            const Vector2 mp = g_hover_override.x >= 0 ? g_hover_override : GetMousePosition();
            const float fs = 13, fs2 = 11;
            const Vector2 a = MeasureTextEx(g_font.bold, hover.label.c_str(), fs, 0.5f);
            const std::string sub = hover.where.empty() ? hover.key : hover.where + "  ·  " + hover.key;
            const Vector2 b = MeasureTextEx(g_font.mono, sub.c_str(), fs2, 0);
            const float w = std::max(a.x, b.x) + 16, h = 40;
            const float x = std::min(mp.x + 16, float(GetScreenWidth()) - w - 6), yy = std::min(mp.y + 18, float(GetScreenHeight()) - h - 6);
            DrawRectangleRounded({x, yy, w, h}, 0.18f, 6, Color{15, 20, 27, 235});
            DrawRectangleRoundedLinesEx({x, yy, w, h}, 0.18f, 6, 1.0f, Color{255, 255, 255, 40});
            DrawTextEx(g_font.bold, hover.label.c_str(), {x + 8, yy + 5}, fs, 0.5f, Color{226, 232, 240, 255});
            DrawTextEx(g_font.mono, sub.c_str(), {x + 8, yy + 22}, fs2, 0, Color{148, 163, 184, 255});
        }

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
        if (int t = ui.tabs({IX, y, IW, 30}, {"OPERATE", "DEVICES", "DIAG", "SETTINGS"}, tab); t >= 0) tab = t;
        y += 38;
        const float map_h = 330, map_y = panel.y + panel.height - map_h - 10;      // 2D rack view, always visible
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
            // fork stepper + TMC2209 UART diagnostics
            by = ui.section({IX, y, IW, 102}, "FORK  ·  NEMA 17 + TMC2209 UART");
            const double sps = std::abs(hal.fork_step_rate());
            ui.label(TextFormat("STEPS %ld   %.0f steps/s   TINES %.1f %s", hal.fork_steps(), sps, nz(std::max(0.0, hal.fork()) * uk), un), IX + 10, by, 11);
            const double avail = hal.fork_force_available(), used = std::abs(hal.fork_force());
            ui.bar({IX + 10, by + 18, IW - 20, 10}, used, hal.fork_force_limit(), {{avail, "AVAILABLE"}}, used > 0.8 * avail ? HM::WARN_C : HM::RUN_C);
            const bool home = hal.fork_home_switch(), reach = hal.fork_max_switch();
            ui.lamp({IX + 18, by + 50}, 4.5f, HM::RUN_C, home);
            ui.label("HOME SWITCH", IX + 28, by + 43, 11, home ? HM::TEXT : HM::MUTED);
            ui.lamp({IX + IW / 2 + 10, by + 50}, 4.5f, HM::RUN_C, reach);
            ui.label("REACH SWITCH", IX + IW / 2 + 20, by + 43, 11, reach ? HM::TEXT : HM::MUTED);
            const auto tmc = hal.tmc_status();
            const Color tc = !tmc.uart_ok || tmc.ot ? HM::ALARM_C : tmc.otpw ? HM::WARN_C : HM::RUN_C;
            ui.lamp({IX + 18, by + 68}, 4.5f, tc, true);
            ui.label(TextFormat("TMC2209 %s  IRUN %.1f/%.1f A  SG %d",
                                !tmc.uart_ok ? "NO UART" : tmc.ot ? "OT 143C" : tmc.otpw ? "OTPW 120C" : "OK",
                                hal.fork_run_a(), hal.fork_hold_a(), tmc.sg_result), IX + 28, by + 61, 10, tc);
            y += 110;
            // sensors + REV O6 virtual board thermal & I2C/UART bus
            by = ui.section({IX, y, IW, 130}, "SENSORS  ·  REV O6 THERMAL & BUS");
            for (int i = 0; i < 2; ++i) {                                     // P08 49E pair + P09 A3144 switches per leg
                const auto leg = i == 0 ? H1 : H2;
                const double va = hal.hall_v(leg, 0), vb = hal.hall_v(leg, 1);
                const bool near = 0.5 * (va + vb) > 2.5 + cfg.hall_present_v;
                const bool s0 = hal.swivel_switch(leg, 0), s90 = hal.swivel_switch(leg, 1);
                const float cx = IX + 10 + i * (IW / 2);
                ui.lamp({cx + 8, by + 7}, 4.5f, HM::RUN_C, near);
                ui.label(TextFormat("%s 49E %.2f / %.2f V", i == 0 ? "H1" : "H2", va, vb), cx + 18, by, 11, near ? HM::TEXT : HM::MUTED);
                ui.lamp({cx + 8, by + 25}, 4.5f, HM::RUN_C, s0);
                ui.label("0 DEG", cx + 18, by + 18, 10, s0 ? HM::TEXT : HM::MUTED);
                ui.lamp({cx + 68, by + 25}, 4.5f, HM::RUN_C, s90);
                ui.label("90 DEG", cx + 78, by + 18, 10, s90 ? HM::TEXT : HM::MUTED);
            }
            by += 18;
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
            const auto bt = ctl.board_thermal();
            const Color btc = bt.over_limit ? HM::ALARM_C : bt.over_warn ? HM::WARN_C : HM::RUN_C;
            ui.lamp({IX + 18, by + 72}, 4.5f, btc, true);
            ui.label(TextFormat("BOARD %s %.0f/%.0f C   BUS: %s %s %s", bt.hottest_name, bt.hottest_c, bt.hottest_limit_c,
                                hal.node_ok(control::DevPca9685) ? "PCA" : "!PCA",
                                hal.node_ok(control::DevMcp23017) ? "MCP" : "!MCP",
                                hal.node_ok(control::DevTmc2209) ? "TMC" : "!TMC"), IX + 28, by + 65, 10, btc);
        } else if (tab == 2) {                                            // ---------------- DIAG
            const bool busy = now.mode == "running";
            float by = ui.section({IX, y, IW, 64}, "DIAGNOSTIC SESSION");
            const float bw3 = (IW - 28) / 3;
            if (ui.button({IX + 10, by, bw3, 30}, "SELF-TEST", HM::Kind::Select, !busy)) ctl.self_test();
            if (ui.button({IX + 14 + bw3, by, bw3, 30}, "CALIBRATE", HM::Kind::Select, !busy)) { ctl.stop(); ctl.calibrate(); }
            if (ui.button({IX + 18 + 2 * bw3, by, bw3, 30}, "CLEAR CODES")) ctl.clear_fault();
            y += 72;
            const auto& stt = ctl.self_test_result();
            int npass = 0;
            for (const auto& it : stt.items) npass += it.pass;
            by = ui.section({IX, y, IW, 44}, "SELF-TEST");
            ui.lamp({IX + IW - 18, by + 6}, 4.5f, stt.pass() ? HM::RUN_C : HM::ALARM_C, stt.ran);
            ui.label(stt.ran ? TextFormat("%d / %d checks pass  ·  t = %.0f s", npass, int(stt.items.size()), stt.time_s) : "not run yet", IX + 10, by, 11,
                     stt.ran && !stt.pass() ? HM::ALARM_C : HM::TEXT);
            y += 52;
            const auto& cal = ctl.calibration();
            const int ncal = int(cal.items.size());
            by = ui.section({IX, y, IW, 24.f + 15.f * std::max(1, ncal)}, cal.valid ? "CALIBRATION  ·  VALID" : "CALIBRATION  ·  NOMINAL VALUES");
            if (ncal == 0) ui.label(busy && now.task == "calibrate" ? now.step.c_str() : "run CALIBRATE after assembly", IX + 10, by - 2, 11);
            for (int i = 0; i < ncal; ++i) {
                const auto& it = cal.items[i];
                ui.lamp({IX + 16, by + 5 + 15.f * i}, 3.5f, it.pass ? HM::RUN_C : HM::ALARM_C, true);
                ui.label(it.name.c_str(), IX + 26, by - 2 + 15.f * i, 11, HM::TEXT);
            }
            y += 32 + 15.f * std::max(1, ncal);
            const auto& codes = ctl.dtcs();
            const int nshow = std::min<int>(int(codes.size()), 6);
            by = ui.section({IX, y, IW, 24.f + 15.f * std::max(1, nshow)}, TextFormat("TROUBLE CODES  ·  %d", int(codes.size())));
            if (codes.empty()) ui.label("none", IX + 10, by - 2, 11);
            for (int i = 0; i < nshow; ++i) {
                const auto& d = codes[codes.size() - 1 - i];                     // newest first
                const auto* info = control::dtc_info(d.code);
                const Color c = !d.active ? HM::MUTED : info && info->severity == control::Severity::Fault ? HM::ALARM_C : HM::WARN_C;
                ui.value(d.code.c_str(), IX + 10, by - 3 + 15.f * i, 12, c);
                ui.label(info ? info->text : "", IX + 76, by - 2 + 15.f * i, 10, d.active ? HM::TEXT : HM::MUTED);
            }
            y += 32 + 15.f * std::max(1, nshow);
            const auto bt = ctl.board_thermal();
            const auto tmc = hal.tmc_status();
            by = ui.section({IX, y, IW, 42}, "REV O6 THERMAL & TMC2209 UART");
            const Color btc = bt.over_limit || tmc.ot ? HM::ALARM_C : bt.over_warn || tmc.otpw ? HM::WARN_C : HM::RUN_C;
            ui.lamp({IX + IW - 18, by + 6}, 4.5f, btc, true);
            ui.label(TextFormat("HOT %s %.0f/%.0f C  ·  TMC %s  SG %d", bt.hottest_name, bt.hottest_c, bt.hottest_limit_c,
                                !tmc.uart_ok ? "NO UART" : tmc.ot ? "OT 143C" : tmc.otpw ? "OTPW 120C" : "OK", tmc.sg_result),
                     IX + 10, by, 10, btc);
            y += 50;
            ui.label(ses.report.empty() ? "report: off" : ("report -> " + ses.report + "  (dashboard: DIAGNOSTICS)").c_str(), IX + 4, y, 10, HM::DIM);
        } else {                                                          // ---------------- SETTINGS
            float by = ui.section({IX, y, IW, 96}, "DISPLAY");
            const float t3 = (IW - 28) / 3;
            auto tog = [&](int i, int row, const char* n, bool v) { return ui.toggle({IX + 10 + i * (t3 + 4), by + row * 28.f, t3, 24}, n, v); };
            if (tog(0, 0, "GHOST RACKS", ghost)) ghost = !ghost;
            if (tog(1, 0, "GRID", show_grid)) show_grid = !show_grid;
            if (tog(2, 0, "RULERS", show_rulers)) show_rulers = !show_rulers;
            if (tog(0, 1, "UNITS CM", units_cm)) units_cm = !units_cm;
            if (tog(1, 1, "MIRROR MOUSE", orbit.mirror)) orbit.mirror = !orbit.mirror;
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
        draw_rack_map({IX, map_y, IW, map_h}, rig, hal, sel_bay, sel_shelf);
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
        const sim::Assembly as = a.seed >= 0 ? sim::Assembly::random(uint64_t(a.seed), p, rig.bays) : sim::Assembly{};
        const std::string report = a.build + "/diag/report.json";
        if (a.diag) return run_diag(rig, p, cfg, fid, as, report);
        Session ses{a.self_test, a.calibrate, report};
        if (a.power) return run_power(rig, p, cfg, a);
        if (a.headless) return run_headless(rig, p, cfg, a.cycles, fid, as, ses);
        if (a.seed >= 0) ses.self_test = ses.calibrate = true;
        SetTraceLogLevel(LOG_WARNING);
        return run_window(rig, p, cfg, a.build, a.shot, a.shot_at, a.mirror_mouse, a.light, a.has_cam ? a.cam : nullptr, a.hide, a.rulers, a.grid, a.bench, a.scale, a.tab, fid, as, ses);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "racklift_sim: %s\n", e.what());
        return 2;
    }
}
