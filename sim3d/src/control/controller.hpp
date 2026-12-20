// control::Controller - the RackLift5 robot controller (the same code the robot will run).
//
//   Controller c(hal, config);
//   c.home();                      // fork to its home switch; the robot must start parked on bay 0's crossings
//   c.pick(0, 0); c.place(1, 1);   // queue tasks (bay, shelf index)
//   c.run_demo_cycle(true);        // or: pick at bay 0 -> place at bay 1 -> back, forever
//   every tick: c.step();          // 200 Hz or faster; reads sensors, drives actuators through Hal only
//
// Motion model of the robot: it climbs only on a bay's vertical rail (pods at 0 deg) and travels only along the
// horizontal rails at z = 0 (pods at 90 deg). Changing between them happens parked on a bay's crossings: the
// Center-Presence deadbolt lets a crossing turn only while a pod is parked on it, so the controller swivels only
// when the crossing Hall sensor confirms it is parked. Position is dead-reckoned from the drive encoder and
// re-zeroed on every crossing (Hall), like the real robot will.
//
// Interlocks (each one stops everything and raises a fault): swivel off a crossing (both legs' Hall sensors must see
// it), drive stall (no motion at high duty), H1 / H2 encoders disagreeing (slip or a broken coupling), step timeout,
// fork end switches disagreeing with the step count, load cell not matching pick / place.
// Raw inputs are conditioned like real firmware: switches and Hall sensors are debounced (Config::debounce_s), the
// position uses the mean of both encoders, and the load cell is averaged before it is compared.
#pragma once
#include <deque>
#include <string>
#include <vector>

#include "control/config.hpp"
#include "control/hal.hpp"

namespace rl::control {

enum class Axis { Vertical, Horizontal };

struct Status {
    std::string mode;          // "idle", "running", "fault"
    std::string task;          // current task, e.g. "pick bay 0 shelf 1"
    std::string step;          // current motion step
    std::string fault;         // empty unless mode == "fault"
    double x = 0, z = 0;       // estimated position, mm (rack frame)
    double swivel_deg = 0;
    double fork_mm = 0;
    double drive_duty = 0;
    int bay = 0;               // nearest bay
    int shelf = -1;            // shelf index if at a shelf height, else -1
    bool carrying = false;
    int tasks_done = 0;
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
    void stop();                       // drop all tasks, stop the drive
    void clear_fault();

    void step();                       // one control tick
    Status status() const;
    bool idle() const { return tasks_.empty() && steps_.empty() && fault_.empty(); }
    const Config& config() const { return cfg_; }

private:
    struct Task { enum Kind { Home, GoTo, Pick, Place, Demo } kind; int bay = 0, shelf = 0; };
    struct Step {
        enum Kind { Drive, Align, Swivel, Fork, ForkHome, Wait, ExpectLoad, Done } kind;
        double target = 0;             // mm (drive / fork), deg (swivel), s (wait), 1/0 (expect load)
        std::string label;
    };

    void plan(const Task& t);                                 // task -> motion steps
    void plan_go_to(int bay, double z);
    bool run_step(Step& s, bool first);                       // true when the step is finished
    bool drive_to(double target, bool first);
    void fail(const std::string& why);
    struct Debounce { bool stable = false, last = false; double since = 0; };
    bool debounced(Debounce& d, bool raw);                    // the raw input once it has held for debounce_s
    bool on_crossing();                                       // both legs' Hall sensors (debounced)
    long encoder() const;                                     // mean of the H1 and H2 encoders
    double pos_along() const;                                 // estimated position on the current axis
    void update_estimate();

    Hal& hal_;
    Config cfg_;
    std::deque<Task> tasks_;
    std::deque<Step> steps_;
    bool step_started_ = false;
    double step_t0_ = 0;
    bool demo_loop_ = false;

    // state estimate
    Axis axis_ = Axis::Vertical;
    double x_ = 0, z_ = 0;                                    // mm
    long enc_ref_ = 0;                                        // encoder count at the axis origin
    double axis_origin_ = 0;                                  // x or z at enc_ref_
    double swivel_ = 0;
    double fork_ = 0;
    bool carrying_ = false;
    std::vector<double> crossing_deg_;

    // drive loop
    double v_meas_ = 0, v_int_ = 0, duty_ = 0, last_t_ = 0, last_pos_ = 0;
    double stall_t_ = 0, settle_t_ = 0, v_prof_ = 0, v_t0_ = 0;

    Debounce home_db_, max_db_, hall_db_[2];
    double load_avg_ = 0;
    std::string task_label_, fault_;
    int tasks_done_ = 0;
};

}  // namespace rl::control
