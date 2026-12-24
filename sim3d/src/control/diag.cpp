#include "control/diag.hpp"

#include <cstdio>

namespace rl::control {

const std::vector<DtcInfo>& dtc_table() {
    static const std::vector<DtcInfo> t = {
        // drive (worm-gear motors, encoders, DRV8871)
        {"DRV-101", Severity::Fault, "drive stall: the motors cannot move the robot", "check for a jam on the rack, the load weight, the battery (VBAT)"},
        {"DRV-102", Severity::Fault, "H1 / H2 drive encoders disagree", "pinion slip or a broken motor coupling: inspect both pinions and set screws"},
        {"DRV-103", Severity::Warning, "drive encoder counts while the robot stands still", "encoder noise: check the encoder cable and its ground"},
        {"DRV-104", Severity::Fault, "a drive motor did not move when driven", "open motor lead or a dead DRV8871 channel: check the umbilical plug and the driver"},
        {"DRV-105", Severity::Fault, "a drive motor or encoder runs the wrong way", "run CALIBRATE (fixes the direction in software) or swap the two motor leads"},
        {"DRV-140", Severity::Warning, "drive motor hot (virtual sensor): cooling pause", "normal under heavy use; if frequent, reduce the load or let the motors cool"},
        // swivel (servos, P09 end-stop switches)
        {"SWV-201", Severity::Fault, "a leg did not reach its swivel end position", "deadbolt still locked (not parked) or servo weak: re-park, check the servo"},
        {"SWV-202", Severity::Fault, "swivel end-stop switches disagree (both or neither)", "check the P09 A3144 switches and the hub magnet"},
        // crossing Hall sensors (P08 49E pair)
        {"HAL-301", Severity::Fault, "a leg's crossing sensor does not see the crossing", "not parked, or a 49E sensor / crossing magnet missing: check P08 and the magnets"},
        {"HAL-303", Severity::Fault, "a crossing Hall sensor reads out of range", "49E disconnected or shorted: check its 3 wires"},
        // fork (stepper, TMC2209 UART, limit switches)
        {"FRK-401", Severity::Fault, "both fork limit switches closed", "a switch is stuck or shorted: check both KW4-3Z-3 switches"},
        {"FRK-402", Severity::Fault, "fork reach / home switch not made where expected", "lost steps (load too heavy or too fast) or a switch moved: re-home, check the T8 nut"},
        {"FRK-410", Severity::Warning, "TMC2209 over-temperature pre-warning (>= 120 C)", "stepper driver running hot: verify 1.0 A IRUN limit and heatsink/blower airflow"},
        {"FRK-411", Severity::Fault, "TMC2209 thermal shutdown (>= 143 C): fork stopped", "driver shut down to protect silicon: let board cool, check heatsink and blower fan"},
        {"FRK-412", Severity::Warning, "TMC2209 StallGuard load warning on fork", "high fork resistance or binding on the T8 lead screw / MGN rails"},
        // load cell
        {"LDC-701", Severity::Fault, "load cell reading out of range", "HX711 or TAL220 wiring: check the 4 load-cell wires and the HX711"},
        {"LDC-702", Severity::Fault, "load cell does not match the pick / place", "load dropped, not picked, or the load cell needs CALIBRATE"},
        // on-board buses, power, board thermal, calibration, motion
        {"BUS-501", Severity::Fault, "an on-board device does not answer (I2C / UART)", "check PCA9685 (0x40), MCP23017 (0x20) I2C pull-ups or TMC2209 UART wiring"},
        {"PWR-601", Severity::Warning, "supply voltage out of range", "charge or replace the 4S battery; check the main fuse and R4 divider"},
        {"PWR-602", Severity::Warning, "battery low: robot parked, new jobs refused", "charge the 4S battery (jobs are accepted again above 14 V)"},
        {"BRD-610", Severity::Warning, "body board part near thermal limit: cooling pause", "high continuous load on XL4015/D2/TMC2209/DRV8871: pausing to cool; check blower fan"},
        {"BRD-611", Severity::Fault, "body board virtual thermal limit reached", "stopped to prevent copper/chip damage: let board cool and check heatsinks/blower"},
        {"CAL-801", Severity::Warning, "robot not calibrated: running on nominal values", "run CALIBRATE after assembly or after replacing a motor, servo or sensor"},
        {"CAL-802", Severity::Fault, "servo end point outside the PWM range", "the servo horn is too far off: refit the 20T gear one tooth towards the neutral mark"},
        {"CAL-803", Severity::Fault, "calibration step failed", "see the calibration certificate for the failed item"},
        {"MOT-901", Severity::Fault, "motion step timed out", "the robot did not arrive in time: check for a jam and the drive"},
    };
    return t;
}

const DtcInfo* dtc_info(const std::string& code) {
    for (const auto& d : dtc_table())
        if (code == d.code) return &d;
    return nullptr;
}

bool SelfTest::pass() const {
    for (const auto& i : items)
        if (!i.pass) return false;
    return ran;
}

namespace {
std::string esc(const std::string& s) {
    std::string o;
    for (char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += c; }
        else if (c == '\n') o += "\\n";
        else o += c;
    }
    return o;
}
std::string num(double v) { char b[32]; std::snprintf(b, sizeof b, "%.4g", v); return b; }
std::string pair(const double v[2]) { return "[" + num(v[0]) + ", " + num(v[1]) + "]"; }
std::string pairi(const int v[2]) { return "[" + std::to_string(v[0]) + ", " + std::to_string(v[1]) + "]"; }
std::string items_json(const std::vector<CalItem>& items) {
    std::string o = "[";
    for (size_t i = 0; i < items.size(); ++i)
        o += std::string(i ? ", " : "") + "{\"name\": \"" + esc(items[i].name) + "\", \"pass\": " + (items[i].pass ? "true" : "false") +
             ", \"detail\": \"" + esc(items[i].detail) + "\"}";
    return o + "]";
}
const char* sev(Severity s) { return s == Severity::Fault ? "fault" : s == Severity::Warning ? "warning" : "info"; }
}  // namespace

std::string report_json(const SelfTest& st, const Calibration& c, const std::vector<DtcRecord>& dtcs, const Health& h,
                        const std::string& source) {
    std::string o = "{\n  \"schema\": \"racklift5.diag/1\",\n  \"robot\": {\"name\": \"RackLift5\", \"source\": \"" + esc(source) + "\"},\n";
    o += "  \"self_test\": {\"ran\": " + std::string(st.ran ? "true" : "false") + ", \"pass\": " + (st.pass() ? "true" : "false") +
         ", \"time_s\": " + num(st.time_s) + ", \"items\": " + items_json(st.items) + "},\n";
    o += "  \"calibration\": {\"valid\": " + std::string(c.valid ? "true" : "false") + ", \"time_s\": " + num(c.time_s) +
         ", \"servo_us0\": " + pair(c.servo_us0) + ", \"servo_us90\": " + pair(c.servo_us90) + ", \"motor_pol\": " + pairi(c.motor_pol) +
         ", \"enc_pol\": " + pairi(c.enc_pol) + ", \"counts_per_mm\": " + pair(c.counts_per_mm) + ", \"hall_diff0_v\": " + pair(c.hall_diff0_v) +
         ", \"hall_slope_v_mm\": " + pair(c.hall_slope_v_mm) + ", \"fork_steps_per_mm\": " + num(c.fork_steps_per_mm) +
         ", \"lc_tare_g\": " + num(c.lc_tare_g) + ", \"lc_gain\": " + num(c.lc_gain) + ", \"base_current_a\": " + pair(c.base_current_a) +
         ", \"items\": " + items_json(c.items) + "},\n";
    o += "  \"dtcs\": [";
    for (size_t i = 0; i < dtcs.size(); ++i) {
        const auto& d = dtcs[i];
        const DtcInfo* info = dtc_info(d.code);
        const auto& f = d.frame;
        o += std::string(i ? "," : "") + "\n    {\"code\": \"" + d.code + "\", \"severity\": \"" + (info ? sev(info->severity) : "fault") +
             "\", \"active\": " + (d.active ? "true" : "false") + ", \"count\": " + std::to_string(d.count) +
             ", \"first_t\": " + num(d.first_t) + ", \"last_t\": " + num(d.last_t) +
             ", \"text\": \"" + esc(info ? info->text : "") + "\", \"action\": \"" + esc(info ? info->action : "") + "\", \"detail\": \"" + esc(d.detail) +
             "\", \"freeze_frame\": {\"t\": " + num(f.t) + ", \"x\": " + num(f.x) + ", \"z\": " + num(f.z) + ", \"swivel\": " + num(f.swivel) +
             ", \"fork\": " + num(f.fork) + ", \"duty\": " + num(f.duty) + ", \"current_a\": " + pair(f.current) + ", \"temp_c\": " + pair(f.temp) +
             ", \"supply_v\": " + num(f.supply_v) + ", \"task\": \"" + esc(f.task) + "\", \"step\": \"" + esc(f.step) + "\"}}";
    }
    o += dtcs.empty() ? "],\n" : "\n  ],\n";
    o += "  \"health\": {\"travel_mm\": " + pair(h.travel_mm) + ", \"peak_current_a\": " + pair(h.peak_current_a) + ", \"max_temp_c\": " +
         pair(h.max_temp_c) + ", \"max_board_temp_c\": " + num(h.max_board_temp_c) + ", \"hottest_part\": \"" + esc(h.hottest_part) +
         "\", \"tmc_otpw_count\": " + std::to_string(h.tmc_otpw_count) + ", \"tmc_ot_count\": " + std::to_string(h.tmc_ot_count) +
         ", \"swivels\": " + std::to_string(h.swivels) + ", \"fork_cycles\": " + std::to_string(h.fork_cycles) +
         ", \"picks\": " + std::to_string(h.picks) + ", \"places\": " + std::to_string(h.places) + ", \"tasks\": " + std::to_string(h.tasks) +
         ", \"run_s\": " + num(h.run_s) + "}\n}\n";
    return o;
}

}  // namespace rl::control
