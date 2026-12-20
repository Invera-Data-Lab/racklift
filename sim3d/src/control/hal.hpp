// control::Hal - the hardware the RackLift5 controller talks to. Nothing else.
//
// The controller (controller.hpp) only calls this interface, so the same controller code runs against:
//   - sim::SimHal   (sim3d/src/sim/sim_hal.*): Jolt physics + simulated devices, for feasibility checks and demos
//   - the firmware  (later): TB6612FNG drive channels, PCA9685 servo PWM, a step/dir driver, HX711, GPIO inputs
//
// The robot's devices, one entry each:
//   2x 370-size 12 V worm-gear motor (one per leg, H1 upper / H2 lower) on the climb / travel pinions, driven together,
//      each with its own quadrature Hall encoder
//   2x TD-8125MG servo (one per leg) turning the pods through 20T:40T, commanded together (PCA9685), no feedback
//   1x NEMA 17 stepper on the T8 lead screw (forklift), open loop, with home and reach limit switches
//   2x Hall sensor (P08 / P09, one per leg) that sees the crossing's magnets when the leg is parked on a crossing
//   1x TAL220 load cell + HX711 (weight on the fork / tray)
// Conventions: millimetres, degrees, seconds. + drive duty moves up on a vertical rail (pods at 0 deg) and toward +x on
// a horizontal rail (pods at 90 deg). Inputs are raw: switches and Hall sensors can bounce, the load cell is noisy and
// samples at its own rate - the controller filters / debounces like real firmware has to.
#pragma once

namespace rl::control {

enum Leg { H1 = 0, H2 = 1 };

class Hal {
public:
    virtual ~Hal() = default;

    virtual double now_s() const = 0;                       // monotonic time

    // ---- drive: both legs' worm-gear motors (two TB6612FNG channels) get the same duty
    virtual void set_drive(double duty) = 0;                // -1 .. 1; 0 = off (the worm gears self-lock)
    virtual long drive_encoder(Leg leg) const = 0;          // counts, + along the current rail direction

    // ---- swivel: both legs' TD-8125MG servos through the 20T:40T gears
    virtual void set_swivel_deg(double pod_deg) = 0;        // pod angle: 0 = vertical rail, 90 = horizontal rail

    // ---- forklift: NEMA 17 on a T8 lead screw (stage 1), 1:2 rack-pinion (stage 2 = tines). Open loop.
    virtual void fork_move_to_steps(long steps, double max_steps_per_s) = 0;
    virtual long fork_steps() const = 0;                    // steps issued so far (the driver's position)
    virtual void fork_set_zero() = 0;                       // after homing on the home switch
    virtual bool fork_home_switch() const = 0;              // KW4-3Z-3 at the retracted end (raw, may bounce)
    virtual bool fork_max_switch() const = 0;               // KW4-3Z-3 at full reach (raw, may bounce)

    // ---- sensors
    virtual bool crossing_hall(Leg leg) const = 0;          // P08 / P09: this leg is parked on a crossing (raw)
    virtual double load_cell_g() const = 0;                 // TAL220 + HX711, tared at start (noisy, sampled)
};

}  // namespace rl::control
