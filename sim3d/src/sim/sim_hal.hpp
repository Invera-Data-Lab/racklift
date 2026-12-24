// sim::SimHal - control::Hal backed by the Jolt model (physics.hpp), the rack's mechanics and the device models
// (devices.hpp). Two device models, switchable at run time (set_fidelity):
//   IDEAL      cheapest: both legs as one force line, exact encoders, instant servos, noiseless sensors
//   REALISTIC  every device on its own: H1 / H2 motors (current, back-EMF, L298N loss, tolerances, reflected rotor
//              inertia, worm self-locking, can temperature), one quadrature encoder per motor, one servo per leg (speed
//              limit, deadband), stepper pull-out curve, HX711 sampling + noise, 49E noise, A3144 hysteresis, switch bounce
// The robot is wired and assembled as Assembly says: nominal by default, or random (--assembly-seed N) like a robot
// fresh off the bench - reversed motor / encoder leads, servo horns a spline off, Hall mounts and magnets off, pinions
// and the lead screw slightly off size, load-cell offset and gain. CALIBRATE (control/calibration.cpp) has to find it.
// Per tick it also enforces what the rack itself enforces: the Center-Presence deadbolt (pods turn only when parked
// on a crossing), the servo hard stops (-0.5 / 90.5 deg), legs that are not lined up with a rail bind, opposed or idle
// worm motors bind (a self-locking worm cannot be back-driven), the rail ends; it picks / places the load and records
// the report metrics.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "control/config.hpp"
#include "control/hal.hpp"
#include "sim/devices.hpp"
#include "sim/physics.hpp"
#include "sim/rig.hpp"

namespace rl::sim {

// How this robot was put together (what CALIBRATE has to find out). Default: exactly as designed.
struct Assembly {
    int motor_pol[2] = {1, 1};             // -1: motor leads swapped (positive duty drives down / -x)
    int enc_pol[2] = {1, 1};               // -1: encoder A / B swapped (counts down going up)
    double horn_deg[2] = {0, 0};           // servo horn off by this at the pod (spline + fitting)
    double hall_mm[2] = {0, 0};            // P08 mount off along the rail (adds to the H1 / H2 nominal offsets)
    double hall_zero_v[2][2] = {{0, 0}, {0, 0}};   // each 49E IC's quiescent offset
    double pinion_scale[2] = {1, 1};       // printed pinion off size: encoder counts per mm of travel
    double fork_scale = 1;                 // real / nominal fork steps per mm (lead screw, rack)
    double lc_offset_g = 0, lc_gain = 1;   // load cell: raw = true x gain + offset
    std::vector<double> magnet_mm;         // [bay * 2 + leg]: crossing magnet off along the rail
    static Assembly random(uint64_t seed, const RobotParams& p, int bays);
    std::string describe() const;          // one line per value, for logs and the DIAGNOSTICS tab
};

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
    SimHal(const Rig& rig, const RobotParams& p, const control::Config& cfg, Fidelity f = Fidelity::Realistic,
           Assembly as = Assembly{});

    // control::Hal
    double now_s() const override { return t_; }
    void set_drive(control::Leg leg, double duty) override { duty_[leg] = std::clamp(duty, -1.0, 1.0); }
    long drive_encoder(control::Leg leg) const override;
    // REV O6 body board: DRV8871 has no current-sense pin and motors have no NTC (< 0 tells Controller to use its
    // encoder-speed model + virtual thermal estimator); sim_motor_temp_c() exposes ground-truth physics temp for logs.
    double motor_current_a(control::Leg) const override { return -1.0; }
    double motor_temp_c(control::Leg) const override { return -1.0; }
    double sim_motor_temp_c(control::Leg leg) const { return heat_[leg].temp_c; }
    void set_servo_us(control::Leg leg, double us) override;
    bool swivel_switch(control::Leg leg, int pos) const override { return sw_pod_[leg][pos ? 1 : 0].state; }
    double hall_v(control::Leg leg, int ic) const override { return hall_[leg].v[ic ? 1 : 0]; }
    void fork_move_to_steps(long steps, double max_steps_per_s) override;
    long fork_steps() const override { return static_cast<long>(std::floor(fork_cmd_steps_)); }
    void fork_set_zero() override;
    void fork_set_current(double run_a, double hold_a) override { fork_run_a_ = run_a; fork_hold_a_ = hold_a; }
    control::TmcStatus tmc_status() const override;
    double fork_run_a() const { return fork_run_a_; }
    double fork_hold_a() const { return fork_hold_a_; }
    const Tmc2209& tmc() const { return tmc_; }
    void set_tmc_temp_override(double c) { tmc_temp_override_ = c; }
    bool fork_home_switch() const override { return sw_home_.state; }
    bool fork_max_switch() const override { return sw_max_.state; }
    double load_cell_raw_g() const override { return lc_.value_g * as_.lc_gain + as_.lc_offset_g; }
    double supply_v() const override { return supply_v_; }
    bool node_ok(int dev) const override { return dev >= 1 && dev <= 3 && node_ok_[dev - 1]; }

    void tick(double dt);              // advance the world one physics step
    void set_fidelity(Fidelity f) { fid_ = f; }
    Fidelity fidelity() const { return fid_; }
    void set_node_ok(int node, bool ok) { if (node >= 1 && node <= 3) node_ok_[node - 1] = ok; }   // unplug a node (tests)
    const Assembly& assembly() const { return as_; }

    // state for the renderer / panel
    double x() const { return phys_->robot_x_mm(); }
    double z() const { return phys_->robot_z_mm(); }
    double swivel() const { return 0.5 * (srv_[0].angle + srv_[1].angle); }
    double swivel_cmd() const { return 0.5 * (srv_[0].cmd + srv_[1].cmd); }
    double servo_us(control::Leg leg) const { return servo_us_[leg]; }
    bool servo_limp(control::Leg leg) const { return servo_us_[leg] <= 0; }
    const Servo& servo(control::Leg leg) const { return srv_[leg]; }
    const WormMotor& motor(control::Leg leg) const { return mot_[leg]; }
    const LoadCell& load_cell() const { return lc_; }
    double speed() const { return phys_->robot_speed_mm_s(); }
    double fork() const { return phys_->fork_mm(); }
    double fork_force() const { return phys_->fork_force_n(); }
    double fork_force_available() const { return fork_force_now_; }
    double fork_step_rate() const { return fork_rate_cur_; }
    double fork_cmd_mm() const { return (fork_cmd_steps_ + fork_zero_) / fork_spm_; }
    bool horizontal() const { return phys_->horizontal(); }
    double drive_force() const { return drive_force_; }
    double drive_available() const;    // force the motors can give at the current duty and speed
    double duty() const { return 0.5 * (duty_[0] * as_.motor_pol[0] + duty_[1] * as_.motor_pol[1]); }   // up / +x
    const char* drive_block() const { return block_; }   // why the drive cannot move now, or ""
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
    const PowerSystem& power() const { return pow_; }
    // something blocks this leg's pod at this angle (jammed servo); 1e9 = free
    void jam_servo(control::Leg leg, double at_deg) { jam_deg_[leg] = at_deg; }
    const std::vector<std::string>& faults() const { return faults_; }

private:
    bool parked_at(int bay) const;
    int parked_bay() const;            // -1 if not parked
    void fault(const std::string& f);
    void drive_ideal(double u, bool hold);
    void drive_realistic(const double u[2], bool hold, double dt);
    void update_servos(double dt);
    void update_sensors();

    const Rig& rig_;
    RobotParams p_;
    control::Config cfg_;
    Fidelity fid_;
    Assembly as_;
    std::unique_ptr<Physics> phys_;
    double t_ = 0, duty_[2] = {0, 0}, enc_[2] = {0, 0};
    double servo_us_[2] = {0, 0};      // last pulse width (0 = limp)
    double servo_target_[2] = {0, 0};  // pod angle the pulse asks for
    double jam_deg_[2] = {1e9, 1e9};
    bool jammed_[2] = {false, false};
    PowerSystem pow_;
    int swivel_bay_ = -1;
    const char* block_ = "";
    double fork_spm_ = 100;            // real steps per mm at the tines
    double fork_cmd_steps_ = 0, fork_target_steps_ = 0, fork_rate_ = 0, fork_zero_ = 0, fork_force_now_ = 0;
    double fork_run_a_ = 0.0, fork_hold_a_ = 0.0;                  // TMC2209 currents the controller set
    double v0_ = 0, stall_force_ = 0, rated_force_ = 0, fork_force_limit_ = 0;
    double drive_force_ = 0, v_cmd_ = 0, m_eff_kg_ = 0, supply_v_ = 12.2;
    std::vector<double> crossing_deg_;
    int load_bay_ = 0, load_shelf_ = 0;
    double carry_dz_ = 0;
    double up_dist_ = 0, up_time_ = 0, down_dist_ = 0, down_time_ = 0;
    double fork_sat_t_ = 0, fork_rate_cur_ = 0;
    bool node_ok_[3] = {true, true, true};
    // devices
    WormMotor mot_[2];
    Thermal heat_[2];
    Servo srv_[2];
    Stepper stp_;
    Tmc2209 tmc_;
    double tmc_est_c_ = 25.0, tmc_temp_override_ = -1.0;
    LoadCell lc_;
    LinearHall hall_[2];
    HallSwitch sw_pod_[2][2];          // [leg][0 deg, 90 deg]
    LimitSwitch sw_home_, sw_max_;
    Rng rng_;
    std::string last_fault_;
    Metrics m_;
    std::vector<std::string> faults_;
};

}  // namespace rl::sim
