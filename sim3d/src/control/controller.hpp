// control::Controller - the RackLift5 robot controller (the same code the robot will run).
//
//   Controller c(hal, config);
//   c.self_test();                 // power-on self-test (bus, supply, sensors, a short motor pulse)
//   c.calibrate();                 // after assembly: measures polarities, servo end points, Hall centre, counts/mm,
//                                  // fork steps/mm, load-cell tare + gain, motor baselines (robot parked at bay 0)
//   c.home(); c.pick(0, 0); c.place(1, 1); c.run_demo_cycle(true);
//   every tick: c.step();          // reads sensors, drives actuators through Hal only
//   c.report_json("robot")         // diagnostics report: self-test, calibration certificate, DTCs, health
//
// Motion model: the robot climbs only on a bay's vertical rail (pods at 0 deg) and travels only along the horizontal
// rails at z = 0 (pods at 90 deg), changing over parked on a bay's crossings (the deadbolt lets a crossing turn only
// then). Position comes from both encoders (each with its calibrated counts/mm) and is re-zeroed on every crossing:
// vertically the bottom of the rail is the crossing centre, horizontally the P08 49E pair centres the robot.
// Swivels are confirmed by the P09 end-stop switches. Every problem raises a DTC (control/diag.hpp) with a freeze
// frame; Fault DTCs stop the robot until clear_fault() (RESET).
#pragma once
#include <deque>
#include <string>
#include <vector>

#include "control/config.hpp"
#include "control/diag.hpp"
#include "control/hal.hpp"
#include "control/thermal_estimator.hpp"

namespace rl::control {

enum class Axis { Vertical, Horizontal };

struct Status {
    std::string mode;          // "idle", "running", "fault"
    std::string task;          // current task, e.g. "pick bay 0 shelf 1"
    std::string step;          // current motion step
    std::string fault;         // empty unless mode == "fault": "CODE: text - detail"
    double x = 0, z = 0;       // estimated position, mm (rack frame)
    double swivel_deg = 0;
    double fork_mm = 0;
    double drive_duty = 0;
    int bay = 0;               // nearest bay
    int shelf = -1;            // shelf index if at a shelf height, else -1
    bool carrying = false;
    int tasks_done = 0;
    double load_g = 0;         // calibrated load-cell reading (filtered)
    std::vector<double> crossing_deg;   // remembered angle of each bay's crossings
};

class Controller {
public:
    Controller(Hal& hal, Config cfg);

    void home();
    void go_to(int bay, int shelf);
    void pick(int bay, int shelf);
    void place(int bay, int shelf);
    void run_demo_cycle(bool loop);    // pick b0 s0 -> place b1 s1 -> pick b1 s1 -> place b0 s0 (-> repeat)
    void self_test();
    void calibrate();                  // needs: parked on bay 0's crossings at the bottom, pods at 0 deg, load on b0 s1
    void stop();                       // drop all tasks, stop the drive
    void clear_fault();                // RESET: active DTCs become stored

    void step();                       // one control tick
    Status status() const;
    bool low_battery() const { return low_battery_; }   // PWR-602: parks, refuses jobs until charged
    bool idle() const { return tasks_.empty() && steps_.empty() && fault_.empty(); }
    const Config& config() const { return cfg_; }

    // diagnostics
    const Calibration& calibration() const { return cal_; }
    void set_calibration(const Calibration& c) { cal_ = c; }
    const SelfTest& self_test_result() const { return st_; }
    const std::vector<DtcRecord>& dtcs() const { return dtcs_; }
    const Health& health() const { return health_; }
    const ThermalEstimator& thermal() const { return thermal_; }
    ThermalSummary board_thermal() const { return thermal_.summary(); }
    std::string report_json(const std::string& source) const;
    int report_version() const { return report_ver_; }   // changes whenever the report content changes

private:
    struct Task { enum Kind { Home, GoTo, Pick, Place, Demo, SelfTest, Calibrate } kind; int bay = 0, shelf = 0; };
    struct Step {
        enum Kind { Drive, Centre, Swivel, Fork, ForkHome, Wait, ExpectLoad, Cool, Done,
                    SelfTestRun, CalStart, CalPolarity, CalHall, CalServo, CalTravelStart, CalScan, CalCounts,
                    CalForkSpan, CalTare, CalSpan, CalFinish } kind;
        double target = 0;             // mm (drive / fork), deg (swivel), s (wait), 1/0 (expect load)
        std::string label;
        int phase = 0;                 // sub-state for multi-phase steps
    };

    void plan(const Task& t);                                 // task -> motion steps
    void plan_go_to(int bay, double z);
    void plan_calibrate();
    bool run_step(Step& s, bool first);                       // true when the step is finished
    bool run_cal_step(Step& s, bool first);                   // calibration / self-test steps (calibration.cpp)
    bool drive_to(double target, bool first);
    void raise(const char* code, const std::string& detail);  // DTC; Fault severity stops the robot
    void fail(const std::string& why);
    struct Debounce { bool stable = false, last = false; double since = 0; };
    bool debounced(Debounce& d, bool raw);                    // the raw input once it has held for debounce_s
    void reset_debounce(Debounce& d, bool raw);               // start from the input's present state (step start)
    // hardware with calibration applied
    void drive_out(double duty);                              // both legs, with motor_pol
    double leg_mm(int i) const;                               // this leg's encoder in mm (enc_pol, counts/mm)
    double mean_mm() const;
    void servo_to(double pod_deg);                            // both legs, calibrated pulse widths
    void release_servos();                                    // no pulses: both servos limp (a jammed one must not keep pushing)
    bool hall_present(int i) const;
    double hall_diff(int i) const;
    double hall_mean(int i) const;
    double load_g() const;
    double effective_motor_current_a(int i) const;
    double effective_motor_temp_c(int i) const;
    double pos_along() const;                                 // estimated position on the current axis
    void update_estimate();
    void rezero(double x, double z);
    void update_health(double dt);
    void update_thermal(double dt);
    void update_tmc_diag();
    void update_battery(double dt);
    bool allowed_on_low_battery(const Task& t) const;
    FreezeFrame frame() const;

    Hal& hal_;
    Config cfg_;
    Calibration cal_;
    SelfTest st_;
    std::vector<DtcRecord> dtcs_;
    Health health_;
    ThermalEstimator thermal_;
    bool tmc_otpw_latched_ = false, tmc_sg_latched_ = false, board_warn_latched_ = false;
    double fork_run_a_ = 1.0, fork_hold_a_ = 0.5;
    long last_fork_steps_ = 0;
    int report_ver_ = 0;

    std::deque<Task> tasks_;
    std::deque<Step> steps_;
    bool step_started_ = false;
    double step_t0_ = 0;
    bool demo_loop_ = false;
    bool low_battery_ = false, low_parked_ = false;
    double supply_avg_ = 0;

    // state estimate
    Axis axis_ = Axis::Vertical;
    double x_ = 0, z_ = 0;                                    // mm
    double ref_mm_ = 0;                                       // mean encoder mm at the axis origin
    double drive_skew_ = 0;                                   // H1 - H2 encoder mm at the last re-zero
    double axis_origin_ = 0;                                  // x or z at ref_mm_
    double swivel_ = 0;
    bool servos_on_ = false;
    enum class SwivelPhase { Wait, Turn, BackOff } swivel_phase_ = SwivelPhase::Wait;
    double swivel_ready_t_ = -1e9;                            // after a jam: no swivel before this time
    std::string jam_detail_;
    double fork_ = 0;
    bool carrying_ = false;
    std::vector<double> crossing_deg_;

    // drive loop
    double v_meas_ = 0, v_int_ = 0, duty_ = 0, last_t_ = 0, last_pos_ = 0;
    double stall_t_ = 0, settle_t_ = 0, v_prof_ = 0, v_t0_ = 0, wrong_dir_t_ = 0;
    double speed_limit_ = 0;                                  // > 0: slower drive (calibration scans)
    double centre_ok_t_ = 0;

    Debounce home_db_, max_db_, sw_db_[2][2];
    double load_avg_ = 0;
    std::string task_label_, fault_;
    int tasks_done_ = 0;
    double last_tick_ = 0, last_leg_mm_[2] = {0, 0};

    // calibration work data
    struct Sample { double x, d0, d1, m0, m1; };              // position, 49E difference + mean excess per leg
    std::vector<Sample> scan_;
    double cal_raw0_[2] = {0, 0}, acc_[4] = {0, 0, 0, 0};
    int acc_n_ = 0, combo_ = 0;
    double sweep_us_[2] = {0, 0};
    int sweep_state_[2] = {0, 0};                             // servo sweep per leg: 0 looking, 1 switch seen, 2 edge found
    double pol_moved_[4][2] = {}, pol_amps_[4] = {};          // polarity pulses: encoder counts, mean current
    bool cal_travel_ = false, scan_first_ = false;            // measuring the no-load current while travelling
    double base_acc_[2] = {0, 0};
    int base_n_ = 0;
};

}  // namespace rl::control
