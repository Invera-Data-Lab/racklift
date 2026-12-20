// control::Hal - the hardware the RackLift5 controller talks to. Nothing else.
//
// The controller (controller.hpp) only calls this interface, so the same controller code runs against:
//   - sim::SimHal   (sim3d/src/sim/sim_hal.*): Jolt physics + simulated sensors, for feasibility checks and demos
//   - the firmware  (later): TB6612FNG drive channels, PCA9685 servo PWM, a step/dir driver, HX711, GPIO Hall inputs
//
// Conventions: millimetres, degrees, seconds. "Drive" = both legs' 370-size worm-gear motors (H1 + H2 pinions on the
// same rail, driven together). + duty moves up on a vertical rail (swivel 0 deg) and toward +x on a horizontal rail
// (swivel 90 deg).
#pragma once

namespace rl::control {

class Hal {
public:
    virtual ~Hal() = default;

    virtual double now_s() const = 0;                       // monotonic time

    // ---- drive: 2x worm-gear motor on the climb/travel pinions (TB6612FNG), quadrature encoder on H1
    virtual void set_drive(double duty) = 0;                // -1 .. 1; 0 = off (the worm gear self-locks)
    virtual long drive_encoder() const = 0;                 // counts, + along the current rail direction

    // ---- swivel: TD-8125MG servos (PCA9685) through the 20T:40T gear; both legs together
    virtual void set_swivel_deg(double pod_deg) = 0;        // pod angle: 0 = vertical rail, 90 = horizontal rail

    // ---- forklift: NEMA 17 on a T8 lead screw (stage 1), 1:2 rack-pinion (stage 2 = tines). Open loop.
    virtual void fork_move_to_steps(long steps, double max_steps_per_s) = 0;
    virtual long fork_steps() const = 0;                    // steps issued so far (the driver's position)
    virtual void fork_set_zero() = 0;                       // after homing on the home switch
    virtual bool fork_home_switch() const = 0;              // KW4-3Z-3 at the retracted end
    virtual bool fork_max_switch() const = 0;               // KW4-3Z-3 at full reach

    // ---- sensors
    virtual bool crossing_hall() const = 0;                 // P08/P09 Hall sees the crossing's magnets (parked on it)
    virtual double load_cell_g() const = 0;                 // TAL220 + HX711, tared at start
};

}  // namespace rl::control
