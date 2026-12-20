// sim::SimHal - control::Hal backed by the Jolt model (physics.hpp) and the rack's mechanics.
//
// What it simulates, per tick:
//   drive   2 DC worm-gear motors as a torque-speed line: at duty d the pinions push up to |d| x stall force and run
//           at up to d x no-load speed. Self-locking worm: with the motor off, or when the load would back-drive
//           it, the robot holds its position instead of moving backwards.
//   swivel  servo slew through the 1:2 gear; only possible where the deadbolt lets the crossing turn (pods parked
//           on a bay's crossings within the deadbolt tolerance). The rail slider switches axis when it completes.
//   fork    open-loop stepper: the commanded position ramps at the step rate; the tines follow through a force-limited
//           motor (stepper torque x lead screw x 1:2). Falling more than 1 mm behind = lost steps.
//   load    picked when the tines are under it and the robot lifts; set down when the robot lowers onto a shelf.
//   sensors encoder (counts per mm from the config), crossing Hall window, fork end switches, load cell.
// "Mechanical" faults the rack itself would cause (driving into a turned crossing, swivelling off a crossing,
// hitting a rail end) are recorded in faults(), separately from the controller's own fault handling.
#pragma once
#include <memory>
#include <string>
#include <vector>

#include "control/config.hpp"
#include "control/hal.hpp"
#include "sim/physics.hpp"
#include "sim/rig.hpp"

namespace rl::sim {

struct Metrics {
    double climb_force_max_n = 0;      // peak drive force while climbing
    double climb_force_hold_n = 0;     // force to hold the robot (+ load) still on the vertical rail
    double climb_speed_up_mm_s = 0, climb_speed_down_mm_s = 0;
    double fork_force_max_n = 0;
    double fork_lag_max_mm = 0;
    double max_load_carried_kg = 0;
    double drive_energy_j = 0;         // mechanical work by the drive
    int picks = 0, places = 0, swivels = 0;
};

class SimHal final : public control::Hal {
public:
    SimHal(const Rig& rig, const RobotParams& p, const control::Config& cfg);

    // control::Hal
    double now_s() const override { return t_; }
    void set_drive(double duty) override { duty_ = duty; }
    long drive_encoder() const override;
    void set_swivel_deg(double deg) override;
    void fork_move_to_steps(long steps, double max_steps_per_s) override;
    long fork_steps() const override { return static_cast<long>(fork_cmd_steps_); }
    void fork_set_zero() override;
    bool fork_home_switch() const override;
    bool fork_max_switch() const override;
    bool crossing_hall() const override;
    double load_cell_g() const override;

    void tick(double dt);              // advance the world one physics step

    // state for the renderer / HUD
    double x() const { return phys_->robot_x_mm(); }
    double z() const { return phys_->robot_z_mm(); }
    double swivel() const { return swivel_; }
    double swivel_cmd() const { return swivel_cmd_; }   // servo command (pod angle)
    double speed() const { return phys_->robot_speed_mm_s(); }   // along the current rail, mm/s
    double fork_force() const { return phys_->fork_force_n(); }
    double fork_cmd_mm() const { return (fork_cmd_steps_ + fork_zero_) / cfg_.fork.steps_per_mm(); }
    bool horizontal() const { return phys_->horizontal(); }
    double fork() const { return phys_->fork_mm(); }
    double drive_force() const { return drive_force_; }
    double drive_available() const;    // force the motors can give at the current duty and speed
    double duty() const { return duty_; }
    bool carrying() const { return phys_->load_attached(); }
    bool crossing_locked(int bay) const { return !parked_at(bay); }
    double crossing_deg(int bay) const { return crossing_deg_[bay]; }
    void load_pose(double& x, double& y, double& z) const;   // render position of the load (mm)
    int load_bay() const { return load_bay_; }
    int load_shelf() const { return load_shelf_; }
    double weight_n() const;           // robot + carried load
    double stall_force_total() const { return stall_force_; }
    double rated_force_total() const { return rated_force_; }
    double fork_force_limit() const { return fork_force_limit_; }
    const Metrics& metrics() const { return m_; }
    const std::vector<std::string>& faults() const { return faults_; }

private:
    bool parked_at(int bay) const;
    int parked_bay() const;            // -1 if not parked
    void fault(const std::string& f);

    const Rig& rig_;
    RobotParams p_;
    control::Config cfg_;
    std::unique_ptr<Physics> phys_;
    double t_ = 0, duty_ = 0, enc_ = 0, last_along_ = 0;
    double swivel_ = 0, swivel_cmd_ = 0;
    int swivel_bay_ = -1;
    double fork_cmd_steps_ = 0, fork_target_steps_ = 0, fork_rate_ = 0, fork_zero_ = 0;
    double v0_ = 0, stall_force_ = 0, rated_force_ = 0, fork_force_limit_ = 0;
    double drive_force_ = 0;
    std::vector<double> crossing_deg_;
    int load_bay_ = 0, load_shelf_ = 0;
    double carry_dz_ = 0;
    double up_dist_ = 0, up_time_ = 0, down_dist_ = 0, down_time_ = 0;
    double fork_sat_t_ = 0, fork_rate_cur_ = 0;
    std::string last_fault_;
    Metrics m_;
    std::vector<std::string> faults_;
};

}  // namespace rl::sim
