#include "sim/report.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>

namespace rl::sim {

namespace {
constexpr double G = 9.81;
std::string fmt(const char* f, double a = 0, double b = 0, double c = 0, double d = 0) {
    char buf[256];
    std::snprintf(buf, sizeof buf, f, a, b, c, d);
    return buf;
}
// margin < fail_below: FAIL, < warn_below: WARN
Check margin_check(const std::string& name, double avail, double need, double warn_below, const std::string& detail,
                   double fail_below = 1.0) {
    Check c{name, detail, need > 0 ? avail / need : 99.0, 0};
    c.level = c.margin < fail_below ? 2 : c.margin < warn_below ? 1 : 0;
    return c;
}
}  // namespace

Report make_report(const Rig& rig, const RobotParams& p, const SimHal& hal, const control::Status& st, double t, int tasks_expected) {
    Report r;
    const Metrics& m = hal.metrics();
    const double robot = rig.robot_kg, load = p.payload_kg;
    const double w = (robot + load) * G;                                       // climbing with the load

    // 1. the cycle itself
    Check cyc{"task cycle", fmt("%.0f / %.0f tasks done in %.1f s of robot time", st.tasks_done, tasks_expected, t), 1, 0};
    if (st.mode == "fault") { cyc.level = 2; cyc.detail += "; controller fault: " + st.fault; }
    else if (st.tasks_done < tasks_expected) { cyc.level = 2; cyc.detail += "; did not finish"; }
    r.checks.push_back(cyc);
    Check mech{"rack mechanics", hal.faults().empty() ? "no rail gaps, deadbolt or end-stop violations" : hal.faults().front(), 1,
               hal.faults().empty() ? 0 : 2};
    r.checks.push_back(mech);

    // 2. climbing: stall force must lift robot + load; above the rated force the motors run hot and slow
    r.checks.push_back(margin_check("climb force (stall)", hal.stall_force_total(), w + p.rolling_drag_n, 1.5,
        fmt("2 motors give %.0f N at stall; robot %.2f kg + load %.2f kg need %.0f N", hal.stall_force_total(), robot, load, w + p.rolling_drag_n)));
    r.checks.push_back(margin_check("climb force (rated)", hal.rated_force_total(), w + p.rolling_drag_n, 1.0,
        fmt("rated %.0f N vs %.0f N needed: above rating = hot, slow motors (measured climb speed %.0f mm/s)",
            hal.rated_force_total(), w + p.rolling_drag_n, m.climb_speed_up_mm_s), 0.0));
    Check hold{"hold position", p.self_locking ? "worm gear self-locks: holds the robot at any height with the motors off"
                                               : "NOT self-locking: the robot falls when the motors stop", 1, p.self_locking ? 0 : 2};
    r.checks.push_back(hold);

    // 2b. per-motor (REALISTIC device model): peak current of each worm motor vs its stall current, encoder agreement
    if (hal.fidelity() == Fidelity::Realistic) {
        for (int i = 0; i < 2; ++i) {
            const auto& mo = hal.motor(i == 0 ? control::H1 : control::H2);
            const double stall_a = mo.v_supply / (mo.r_ohm * mo.r_tol), peak = m.motor_current_max_a[i];
            r.checks.push_back(margin_check(i == 0 ? "H1 motor current" : "H2 motor current", stall_a, std::max(peak, 1e-3), 1.6,
                fmt("peak %.2f A of %.2f A stall (12 V / %.1f ohm): above ~60 %% of stall the windings heat up", peak, stall_a, mo.r_ohm * mo.r_tol)));
        }
        Check enc{"H1 / H2 encoders", fmt("largest difference %.2f mm over the run (controller faults above 3 mm)", m.encoder_mismatch_max_mm), 1,
                  m.encoder_mismatch_max_mm > 3.0 ? 2 : m.encoder_mismatch_max_mm > 1.5 ? 1 : 0};
        r.checks.push_back(enc);
    }

    // 3. forklift: stepper force at the tines vs drag + accelerating the stages; moment of the load at full reach
    const double fork_need = std::max(m.fork_force_max_n, p.fork_drag_n);
    r.checks.push_back(margin_check("fork drive", hal.fork_force_limit(), fork_need, 2.0,
        fmt("stepper gives %.0f N at the tines, peak needed %.1f N, worst lag %.2f mm", hal.fork_force_limit(), fork_need, m.fork_lag_max_mm)));
    const double moment = load * G * rig.fork_reach / 1000.0;                   // N.m about the legs
    const double wheel = moment / (p.wheel_span_mm / 1000.0);
    Check mom{"load at full reach", fmt("%.2f kg at %.0f mm = %.2f N.m on the legs: %.1f N push/pull pair on the H1/H2 wheels",
                                        load, rig.fork_reach, moment, wheel), 1, 0};
    r.checks.push_back(mom);

    // 4. swivel: servo torque through the 1:2 gear vs pod drag
    r.checks.push_back(margin_check("swivel servo", p.servo_nm * p.swivel_ratio, p.pod_drag_nm, 3.0,
        fmt("%.2f N.m at the pod (servo x %.0f) vs %.2f N.m drag (estimate); %.0f swivels", p.servo_nm * p.swivel_ratio, p.swivel_ratio,
            p.pod_drag_nm, m.swivels)));

    for (const Check& c : r.checks) r.level = std::max(r.level, c.level);
    return r;
}

std::string Report::text() const {
    static const char* tag[] = {"PASS", "WARN", "FAIL"};
    std::string s;
    for (const Check& c : checks) {
        char head[96];
        if (c.margin != 1 || c.level) std::snprintf(head, sizeof head, "  %s  %-22s x%-5.2f ", tag[c.level], c.name.c_str(), c.margin);
        else std::snprintf(head, sizeof head, "  %s  %-22s       ", tag[c.level], c.name.c_str());
        s += head + c.detail + "\n";
    }
    s += std::string("  => ") + tag[level] + (level == 0 ? ": the robot can do this cycle with margin\n"
                                              : level == 1 ? ": works, but outside a rating - see WARN lines\n"
                                                           : ": cannot do this cycle - see FAIL lines\n");
    return s;
}

// ------------------------------------------------------------------ diagnostics
bool CalTruth::ok() const {
    for (int i = 0; i < n; ++i)
        if (std::abs(found[i] - truth[i]) > tol) return false;
    return true;
}

std::vector<CalTruth> calibration_truth(const RobotParams& p, const control::Config& cfg, const SimHal& hal, const control::Calibration& cal) {
    const Assembly& a = hal.assembly();
    std::vector<CalTruth> v;
    auto two = [&](const char* name, double t0, double t1, double f0, double f1, double tol) {
        CalTruth c; c.name = name; c.truth[0] = t0; c.truth[1] = t1; c.found[0] = f0; c.found[1] = f1; c.tol = tol; v.push_back(c);
    };
    auto one = [&](const char* name, double t, double f, double tol) {
        CalTruth c; c.name = name; c.truth[0] = t; c.found[0] = f; c.n = 1; c.tol = tol; v.push_back(c);
    };
    two("motor direction", a.motor_pol[0], a.motor_pol[1], cal.motor_pol[0], cal.motor_pol[1], 0.0);
    two("encoder direction", a.enc_pol[0], a.enc_pol[1], cal.enc_pol[0], cal.enc_pol[1], 0.0);
    const double us0[2] = {p.servo_us0 - a.horn_deg[0] * p.servo_us_per_deg, p.servo_us0 - a.horn_deg[1] * p.servo_us_per_deg};
    two("servo us at 0 deg", us0[0], us0[1], cal.servo_us0[0], cal.servo_us0[1], 1.0 * p.servo_us_per_deg);        // 1 deg
    two("servo us at 90 deg", us0[0] + 90 * p.servo_us_per_deg, us0[1] + 90 * p.servo_us_per_deg, cal.servo_us90[0], cal.servo_us90[1],
        1.0 * p.servo_us_per_deg);
    const bool real = hal.fidelity() == Fidelity::Realistic;
    const double cpm = cfg.drive.counts_per_mm();
    two("encoder counts / mm", cpm * (real ? hal.motor(control::H1).pitch_tol : a.pinion_scale[0]),
        cpm * (real ? hal.motor(control::H2).pitch_tol : a.pinion_scale[1]), cal.counts_per_mm[0], cal.counts_per_mm[1], 0.002 * cpm);
    one("fork steps / mm", cfg.fork.steps_per_mm() * a.fork_scale, cal.fork_steps_per_mm, 0.003 * cfg.fork.steps_per_mm());
    one("load cell tare (g)", a.lc_offset_g, cal.lc_tare_g, 3.0);
    one("load cell gain", 1.0 / a.lc_gain, cal.lc_gain, 0.01);
    return v;
}

namespace {
std::string jnum(double v) { char b[32]; std::snprintf(b, sizeof b, "%.5g", v); return b; }
std::string jesc(const std::string& s) {
    std::string o;
    for (char c : s) { if (c == '"' || c == '\\') o += '\\'; if (c == '\n') { o += "\\n"; continue; } o += c; }
    return o;
}
}  // namespace

std::string diag_json(const control::Controller& ctl, const RobotParams& p, const SimHal& hal, const std::string& source) {
    std::string o = ctl.report_json(source);
    const size_t end = o.rfind('}');
    if (end == std::string::npos) return o;
    std::string sim = ",\n  \"sim\": {\"fidelity\": \"" + std::string(hal.fidelity() == Fidelity::Realistic ? "realistic" : "ideal") +
                      "\", \"t\": " + jnum(hal.now_s()) + ", \"assembly\": \"" + jesc(hal.assembly().describe()) + "\", \"truth\": [";
    const auto truth = calibration_truth(p, ctl.config(), hal, ctl.calibration());
    for (size_t i = 0; i < truth.size(); ++i) {
        const auto& c = truth[i];
        sim += std::string(i ? ", " : "") + "{\"name\": \"" + c.name + "\", \"truth\": [" + jnum(c.truth[0]) + (c.n > 1 ? ", " + jnum(c.truth[1]) : "") +
               "], \"found\": [" + jnum(c.found[0]) + (c.n > 1 ? ", " + jnum(c.found[1]) : "") + "], \"ok\": " + (c.ok() ? "true" : "false") + "}";
    }
    sim += "]}\n";
    size_t cut = end;
    while (cut > 0 && (o[cut - 1] == '\n' || o[cut - 1] == ' ')) --cut;
    return o.substr(0, cut) + sim + "}\n";
}

std::string diag_text(const control::Controller& ctl, const RobotParams& p, const SimHal& hal) {
    std::string o;
    const auto& st = ctl.self_test_result();
    o += std::string("SELF-TEST  ") + (st.ran ? (st.pass() ? "PASS" : "FAIL") : "not run") + "\n";
    for (const auto& it : st.items) o += std::string("  ") + (it.pass ? "PASS  " : "FAIL  ") + it.name + ": " + it.detail + "\n";
    const auto& cal = ctl.calibration();
    o += std::string("\nCALIBRATION CERTIFICATE  ") + (cal.valid ? "VALID" : "NOT VALID") + "\n";
    for (const auto& it : cal.items) o += std::string("  ") + (it.pass ? "PASS  " : "FAIL  ") + it.name + ": " + it.detail + "\n";
    o += "\nSIM CHECK: calibration vs how this robot was assembled\n";
    std::string as = hal.assembly().describe();
    for (size_t b = 0, e; b < as.size(); b = e + 1) { e = as.find('\n', b); if (e == std::string::npos) e = as.size(); o += "  assembled  " + as.substr(b, e - b) + "\n"; }
    for (const auto& c : calibration_truth(p, ctl.config(), hal, cal)) {
        o += std::string("  ") + (c.ok() ? "OK    " : "OFF   ") + c.name + ": found " + jnum(c.found[0]) + (c.n > 1 ? " / " + jnum(c.found[1]) : "") +
             ", true " + jnum(c.truth[0]) + (c.n > 1 ? " / " + jnum(c.truth[1]) : "") + "\n";
    }
    o += "\nTROUBLE CODES\n";
    if (ctl.dtcs().empty()) o += "  none\n";
    for (const auto& d : ctl.dtcs()) {
        const auto* info = control::dtc_info(d.code);
        o += "  " + d.code + (d.active ? "  ACTIVE  " : "  stored  ") + (info ? info->text : "") + " - " + d.detail + fmt("  (x%.0f, t = %.1f s)\n", d.count, d.first_t);
    }
    return o;
}

bool write_file(const std::string& path, const std::string& text) {
    std::error_code ec;
    const auto dir = std::filesystem::path(path).parent_path();
    if (!dir.empty()) std::filesystem::create_directories(dir, ec);
    const std::string tmp = path + ".tmp";
    {
        std::ofstream f(tmp, std::ios::binary);
        if (!f) return false;
        f << text;
        if (!f) return false;
    }
    std::filesystem::rename(tmp, path, ec);                      // atomic swap: a reader never sees half a file
    return !ec;
}

}  // namespace rl::sim
