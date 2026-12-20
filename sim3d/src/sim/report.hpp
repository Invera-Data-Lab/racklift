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

}  // namespace rl::sim
