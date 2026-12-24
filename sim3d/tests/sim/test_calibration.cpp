// Calibration + diagnostics tests: the real controller on the Jolt sim (no graphics), docs/plans/calibration-diagnostics.md.
//   xmake run sim_tests          (from sim3d/; runs at the repo root so sim/build/rig/robot_rig.json resolves)
// For many randomly assembled robots (reversed motor / encoder leads, servo horns off, Hall mounts and magnets off,
// pinions, lead screw and load cell off) in both device models: self-test -> CALIBRATE -> self-test must end with a
// valid calibration that matches the true assembly, and the demo cycle must then run. Plus fault injection: an
// unplugged bus node and a servo horn too far off must raise the right trouble codes.
#include <cstdio>
#include <string>

#include "control/controller.hpp"
#include "sim/report.hpp"
#include "sim/rig.hpp"
#include "sim/sim_hal.hpp"

using namespace rl;

namespace {
int failures = 0;
void check(bool ok, const std::string& what) {
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what.c_str());
    if (!ok) ++failures;
}
void run(sim::SimHal& h, control::Controller& c, double limit, double dt) {
    for (double t = 0; t < limit; t += dt) {
        h.tick(dt);
        c.step();
        if (c.idle() || c.status().mode == "fault") return;
    }
}
bool has(const control::Controller& c, const char* code) {
    for (const auto& d : c.dtcs()) if (d.code == code) return true;
    return false;
}
}  // namespace

int main(int argc, char** argv) {
    const int seeds = argc > 1 ? std::atoi(argv[1]) : 12;
    const sim::Rig rig = sim::load_rig("sim/build/rig/robot_rig.json");
    const sim::RobotParams p = sim::load_params("sim3d/config/robot.json");
    const control::Config cfg = sim::make_control_config(rig, p);
    const double dt = 1.0 / p.physics_hz;

    for (sim::Fidelity fid : {sim::Fidelity::Ideal, sim::Fidelity::Realistic}) {
        const char* fn = fid == sim::Fidelity::Ideal ? "IDEAL" : "REALISTIC";
        int ok_cal = 0, ok_demo = 0;
        std::string bad;
        for (int seed = 1; seed <= seeds; ++seed) {
            sim::SimHal h(rig, p, cfg, fid, sim::Assembly::random(uint64_t(seed), p, rig.bays));
            control::Controller c(h, cfg);
            c.self_test();
            c.calibrate();
            run(h, c, 300, dt);
            bool ok = c.calibration().valid && c.status().mode != "fault";
            for (const auto& t : sim::calibration_truth(p, cfg, h, c.calibration())) ok = ok && t.ok();
            if (!ok) { bad += " " + std::to_string(seed) + "(" + c.status().fault.substr(0, 7) + ")"; continue; }
            ++ok_cal;
            c.home();
            c.run_demo_cycle(false);
            run(h, c, 150, dt);
            if (c.status().mode == "idle" && c.status().tasks_done == 7 && h.faults().empty()) ++ok_demo;
            else bad += " " + std::to_string(seed) + "(demo " + c.status().fault.substr(0, 7) + ")";
        }
        check(ok_cal == seeds, std::string(fn) + ": CALIBRATE recovers the assembly of " + std::to_string(ok_cal) + " / " + std::to_string(seeds) +
                                   " random robots" + (bad.empty() ? "" : "; failed:" + bad));
        check(ok_demo == ok_cal, std::string(fn) + ": demo cycle runs after CALIBRATE on " + std::to_string(ok_demo) + " / " + std::to_string(ok_cal));
    }
    {   // missing MCP23017 on I2C: self-test raises BUS-501 and stops
        sim::SimHal h(rig, p, cfg, sim::Fidelity::Realistic);
        h.set_node_ok(control::DevMcp23017, false);
        control::Controller c(h, cfg);
        c.self_test();
        run(h, c, 10, dt);
        check(has(c, "BUS-501") && c.status().mode == "fault", "missing MCP23017 (I2C) -> BUS-501: " + c.status().fault);
    }
    {   // TMC2209 thermal shutdown (>= 143 C over UART): controller stops with FRK-411
        sim::SimHal h(rig, p, cfg, sim::Fidelity::Realistic);
        h.set_tmc_temp_override(148.0);
        control::Controller c(h, cfg);
        c.go_to(0, 1);
        run(h, c, 5, dt);
        check(has(c, "FRK-411") && c.status().mode == "fault", "TMC2209 UART OT (148 C) -> FRK-411: " + c.status().fault);
    }
    {   // a servo horn fitted a whole spline off (7.2 deg at the pod): CALIBRATE refuses with CAL-802
        sim::Assembly as;
        as.horn_deg[0] = -7.2;
        sim::SimHal h(rig, p, cfg, sim::Fidelity::Realistic, as);
        control::Controller c(h, cfg);
        c.calibrate();
        run(h, c, 120, dt);
        check(has(c, "CAL-802") && !c.calibration().valid, "servo horn a spline off -> CAL-802: " + c.status().fault);
    }
    {   // a robot that skipped CALIBRATE reports CAL-801 in its power-on self-test
        sim::SimHal h(rig, p, cfg, sim::Fidelity::Ideal);
        control::Controller c(h, cfg);
        c.self_test();
        run(h, c, 10, dt);
        check(has(c, "CAL-801") && c.status().mode == "idle", "not calibrated -> CAL-801 warning, robot still usable");
    }
    std::printf("\n%s (%d failed)\n", failures ? "TESTS FAILED" : "ALL TESTS PASSED", failures);
    return failures ? 1 : 0;
}
