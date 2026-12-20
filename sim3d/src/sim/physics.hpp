// sim::Physics - the Jolt Physics model of the robot on its rail.
//
// Bodies (metres, kg, z up): the robot (all non-moving robot parts + both legs, mass from robot_rig.json), the fork
// tines (the forklift's moving stages) and the payload. No collision shapes interact: everything is carried by
// constraints, so the numbers that matter (motor force, fork force, load transfer) come straight from constraint
// impulses.
//   robot  <-> world   slider along the current rail (z vertical / x horizontal), rebuilt when the legs swivel; its
//                      motor is the climb/travel drive (velocity mode + force limit, or position hold = worm self-lock)
//   tines  <-> robot   slider along +y with a force-limited position motor = the stepper + lead screw + 1:2 stage
//   load   <-> world   fixed while it rests on a shelf;   load <-> tines fixed while carried
#pragma once
#include <memory>

namespace rl::sim {

class Physics {
public:
    struct Setup {
        double robot_kg = 4.0, tines_kg = 0.05, payload_kg = 0.5;
        double start_x_mm = 0, start_z_mm = 0;
        double x_max_mm = 358.14, z_max_mm = 535.0, fork_reach_mm = 240.0;
        double fork_force_n = 50.0;            // stepper force limit at the tines
        double hold_force_n = 2000.0;          // worm self-lock holding limit
        double load_x_mm = 0, load_y_mm = 240, load_z_mm = 0;
    };
    explicit Physics(const Setup& s);
    ~Physics();

    void set_axis(bool horizontal);            // rebuild the rail slider at the current pose
    void drive_velocity(double v_mm_s, double force_limit_n);
    void drive_hold();                         // position hold (worm gear self-locks)
    void drive_free();                         // motor off and no self-lock: gravity moves the robot
    void fork_velocity(double mm_s);
    void fork_force_limit(double n);          // stepper force available now (falls with speed in REALISTIC)            // stepper: velocity motor with the stepper's force limit
    void attach_load();                        // load becomes fixed to the tines
    void rest_load(double x_mm, double y_mm, double z_mm);    // load fixed to the world here

    void step(double dt);

    double robot_x_mm() const;
    double robot_z_mm() const;
    double robot_speed_mm_s() const;           // along the current axis
    double fork_mm() const;
    double drive_force_n() const;              // motor force along the rail in the last step (+ = up / +x)
    double fork_force_n() const;
    bool load_attached() const;
    bool horizontal() const;

private:
    struct Impl;
    std::unique_ptr<Impl> d_;
};

}  // namespace rl::sim
