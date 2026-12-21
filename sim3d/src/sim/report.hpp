// sim::Report - "can this robot really do it?" from one simulated run.
//
// Combines the rig's mass estimate, the drive / servo / stepper specs (robot.json) and what the physics measured
// (sim_hal Metrics) into checks with a margin each, and an overall PASS / WARN / FAIL.
//   PASS  every check has margin;  WARN  works, but outside a rating (e.g. above the motor's rated torque);
//   FAIL  the cycle did not complete, the rack's mechanics were violated, or a check has no margin.
#pragma once
#include <string>
#include <vector>

#include "control/controller.hpp"
#include "sim/rig.hpp"
#include "sim/sim_hal.hpp"

namespace rl::sim {

struct Check {
    std::string name, detail;
    double margin = 0;         // available / needed (>= 1 works)
    int level = 0;             // 0 pass, 1 warn, 2 fail
};

struct Report {
    std::vector<Check> checks;
    int level = 0;
    std::string text() const;  // printable, one check per line
};

Report make_report(const Rig& rig, const RobotParams& p, const SimHal& hal, const control::Status& st,
                   double sim_seconds, int tasks_expected);

// Diagnostics (docs/plans/calibration-diagnostics.md): what CALIBRATE should have found on this simulated robot,
// from its Assembly, next to what it did find.
struct CalTruth {
    std::string name;
    double truth[2] = {0, 0}, found[2] = {0, 0};
    int n = 2;                 // 1: one value (fork, load cell)
    double tol = 0;            // |found - truth| within this = OK
    bool ok() const;
};
std::vector<CalTruth> calibration_truth(const RobotParams& p, const control::Config& cfg, const SimHal& hal, const control::Calibration& cal);
// the controller's report (schema racklift5.diag/1) + a "sim" block: fidelity, assembly, truth vs found
std::string diag_json(const control::Controller& ctl, const RobotParams& p, const SimHal& hal, const std::string& source);
std::string diag_text(const control::Controller& ctl, const RobotParams& p, const SimHal& hal);   // for the terminal
bool write_file(const std::string& path, const std::string& text);      // creates the folder; false on error

}  // namespace rl::sim
