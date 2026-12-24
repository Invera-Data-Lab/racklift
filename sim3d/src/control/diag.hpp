// control::diag - the robot's diagnostics data, shared by the controller, the sim and (later) the firmware.
//
//   DTC table      every fault the robot can report: code (subsystem + number), severity, text, what to do
//   DtcRecord      one reported fault: state (active / stored), count, first / last time, freeze frame, detail
//   Health         wear and use counters: travel per motor, swivels, fork cycles, hours, peak currents, temperatures
//   Calibration    per-unit values measured by CALIBRATE (servo end points, polarities, counts / mm, Hall centre,
//                  fork steps / mm, load-cell tare + gain, motor baselines) + the result of each calibration item
//   SelfTest       the power-on self-test: one line per check, pass / fail + detail
//   report_json()  all of it as one JSON document (schema "racklift5.diag/1"), what the laptop tool reads
// Plain C++ (no I/O, no libraries) so the firmware builds it as is.
#pragma once
#include <string>
#include <vector>

namespace rl::control {

enum class Severity { Info, Warning, Fault };          // Fault stops the robot; Warning / Info are logged only

struct DtcInfo {
    const char* code;        // e.g. "DRV-102"
    Severity severity;
    const char* text;        // what happened
    const char* action;      // what to do about it
};
const std::vector<DtcInfo>& dtc_table();
const DtcInfo* dtc_info(const std::string& code);

struct FreezeFrame {         // the robot's state at the moment a DTC was raised
    double t = 0, x = 0, z = 0, swivel = 0, fork = 0, duty = 0;
    double current[2] = {0, 0}, temp[2] = {0, 0}, supply_v = 0;
    std::string task, step;
};

struct DtcRecord {
    std::string code, detail;
    bool active = true;      // active until cleared (RESET), then stored
    int count = 0;
    double first_t = 0, last_t = 0;
    FreezeFrame frame;
};

struct Health {
    double travel_mm[2] = {0, 0};    // H1, H2 pinion travel
    double peak_current_a[2] = {0, 0}, max_temp_c[2] = {0, 0};
    double max_board_temp_c = 25.0;  // peak virtual board temperature across all 14 REV O6 parts
    std::string hottest_part = "U_ESP";
    int tmc_otpw_count = 0, tmc_ot_count = 0;
    int swivels = 0, fork_cycles = 0, picks = 0, places = 0, tasks = 0;
    double run_s = 0;
};

struct CalItem { std::string name; bool pass = false; std::string detail; };

struct Calibration {
    bool valid = false;              // false: nominal values, CALIBRATE has not run on this robot
    double servo_us0[2] = {600, 600}, servo_us90[2] = {2400, 2400};   // PWM for pod 0 / 90 deg, per leg
    int motor_pol[2] = {1, 1}, enc_pol[2] = {1, 1};                   // +1 / -1: wiring direction fixes
    double counts_per_mm[2] = {60.02, 60.02};                          // per encoder (pinion size)
    double hall_diff0_v[2] = {0, 0};                                   // 49E V_A - V_B at the crossing centre
    double hall_slope_v_mm[2] = {0.4, 0.4};                            // its slope (sign = sensor orientation)
    double fork_steps_per_mm = 100.0;
    double lc_tare_g = 0, lc_gain = 1.0;                               // load cell: g = (raw - tare) * gain
    double base_current_a[2] = {0, 0};                                 // no-load travel current (healthy reference)
    double time_s = 0;
    std::vector<CalItem> items;
};

struct SelfTest {
    bool ran = false;
    double time_s = 0;
    std::vector<CalItem> items;      // name / pass / detail
    bool pass() const;
};

// JSON report (schema "racklift5.diag/1"): robot, self_test, calibration, dtcs, health
std::string report_json(const SelfTest& st, const Calibration& cal, const std::vector<DtcRecord>& dtcs, const Health& h,
                        const std::string& source);

}  // namespace rl::control
