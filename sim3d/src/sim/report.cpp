#include "sim/report.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>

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

}  // namespace rl::sim
