// sim::SimHal - control::Hal backed by the Jolt model (physics.hpp), the rack's mechanics and the device models
// (devices.hpp). Two device models, switchable at run time (set_fidelity):
//   IDEAL      both drive motors as one force line, shared exact encoder, instant servos / sensors - cheapest
//   REALISTIC  every device on its own: H1 / H2 motors (current, back-EMF, tolerances, reflected rotor inertia, worm
//              self-locking), one quadrature encoder per motor, one servo per leg (speed limit, deadband), stepper
//              pull-out curve, HX711 sampling + noise, per-leg Hall sensors with hysteresis, bouncing limit switches
// Per tick it also enforces what the rack itself enforces: the Center-Presence deadbolt (swivel only when parked on a
// crossing), rail gaps at turned crossings, rail ends; it picks / places the load and records the report metrics.
#pragma once
#include <cmath>
#include <memory>
#include <string>
#include <vector>

#include "control/config.hpp"
#include "control/hal.hpp"
#include "sim/devices.hpp"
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
    double motor_current_max_a[2] = {0, 0};
    double encoder_mismatch_max_mm = 0;
    double driver_w_max[2] = {0, 0};   // heat in each L298N channel
    double v_terminal_min = 99;        // lowest motor terminal voltage while climbing
    int picks = 0, places = 0, swivels = 0;
};

class SimHal final : public control::Hal {
public:
    SimHal(const Rig& rig, const RobotParams& p, const control::Config& cfg, Fidelity f = Fidelity::Realistic);

    // control::Hal
    double now_s() const override { return t_; }
    void set_drive(double duty) override { duty_ = duty; }
    long drive_encoder(control::Leg leg) const override;
    void set_swivel_deg(double deg) override;
    void fork_move_to_steps(long steps, double max_steps_per_s) override;
    long fork_steps() const override { return static_cast<long>(std::floor(fork_cmd_steps_)); }
    void fork_set_zero() override;
    bool fork_home_switch() const override { return sw_home_.state; }
    bool fork_max_switch() const override { return sw_max_.state; }
    bool crossing_hall(control::Leg leg) const override { return hall_[leg].state; }
    double load_cell_g() const override { return lc_.value_g; }

    void tick(double dt);              // advance the world one physics step
    void set_fidelity(Fidelity f) { fid_ = f; }
    Fidelity fidelity() const { return fid_; }

    // state for the renderer / panel
    double x() const { return phys_->robot_x_mm(); }
    double z() const { return phys_->robot_z_mm(); }
    double swivel() const { return 0.5 * (srv_[0].angle + srv_[1].angle); }
    double swivel_cmd() const { return srv_[0].cmd; }
    const Servo& servo(control::Leg leg) const { return srv_[leg]; }
    const WormMotor& motor(control::Leg leg) const { return mot_[leg]; }
    const LoadCell& load_cell() const { return lc_; }
    double speed() const { return phys_->robot_speed_mm_s(); }
    double fork() const { return phys_->fork_mm(); }
    double fork_force() const { return phys_->fork_force_n(); }
    double fork_force_available() const { return fork_force_now_; }
    double fork_step_rate() const { return fork_rate_cur_; }
    double fork_cmd_mm() const { return (fork_cmd_steps_ + fork_zero_) / cfg_.fork.steps_per_mm(); }
    bool horizontal() const { return phys_->horizontal(); }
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
    void drive_ideal(bool swivelling, bool horiz);
    void drive_realistic(bool swivelling, bool horiz, double dt);

    const Rig& rig_;
    RobotParams p_;
    control::Config cfg_;
    Fidelity fid_;
    std::unique_ptr<Physics> phys_;
    double t_ = 0, duty_ = 0, enc_ = 0;
    int swivel_bay_ = -1;
    double fork_cmd_steps_ = 0, fork_target_steps_ = 0, fork_rate_ = 0, fork_zero_ = 0, fork_force_now_ = 0;
    double v0_ = 0, stall_force_ = 0, rated_force_ = 0, fork_force_limit_ = 0;
    double drive_force_ = 0, v_cmd_ = 0, m_eff_kg_ = 0;
    std::vector<double> crossing_deg_;
    int load_bay_ = 0, load_shelf_ = 0;
    double carry_dz_ = 0;
    double up_dist_ = 0, up_time_ = 0, down_dist_ = 0, down_time_ = 0;
    double fork_sat_t_ = 0, fork_rate_cur_ = 0;
    // devices
    WormMotor mot_[2];
    Servo srv_[2];
    Stepper stp_;
    LoadCell lc_;
    HallSensor hall_[2];
    LimitSwitch sw_home_, sw_max_;
    Rng rng_;
    std::string last_fault_;
    Metrics m_;
    std::vector<std::string> faults_;
};

}  // namespace rl::sim
