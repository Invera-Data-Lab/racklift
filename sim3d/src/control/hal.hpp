// control::Hal - the hardware the RackLift5 controller talks to. Nothing else.
//
// The controller (controller.hpp) only calls this interface, so the same controller code runs against:
//   - sim::SimHal   (sim3d/src/sim/sim_hal.*): Jolt physics + simulated devices, for feasibility checks and demos
//   - the firmware  (later): leg / body nodes on a CAN bus (docs/plans/calibration-diagnostics.md)
//
// The robot's devices, one entry each (H1 = upper leg, H2 = lower leg):
//   2x 370-size 12 V worm-gear motor on an L298N channel, each with a quadrature Hall encoder, a current-sense
//      resistor (L298N SENSE pin) and an NTC on the motor can
//   2x TD-8125MG servo (PCA9685 pulse width) turning the pod through 20T:40T; no position feedback, but
//   2x P09 pair of A3144 Hall switches per leg: closed when the pod is at 0 deg / at 90 deg
//   2x P08 pair of 49E linear Hall ICs per leg, 8 mm apart: their difference is ~0 V at a crossing's centre
//   1x NEMA 17 stepper (T8 lead screw, 1:2 stage = forklift) with home and reach limit switches
//   1x TAL220 load cell + HX711 (raw grams: the controller applies the calibrated tare and gain)
//   bus: main controller + 3 nodes (1 = H1 leg, 2 = H2 leg, 3 = body), 12 V supply
// Everything is raw, as the real parts deliver it: wiring may be reversed, switches bounce, sensors are noisy. The
// controller's calibration (control::Calibration) and filtering turn this into usable values.
#pragma once

namespace rl::control {

enum Leg { H1 = 0, H2 = 1 };

class Hal {
public:
    virtual ~Hal() = default;

    virtual double now_s() const = 0;                       // monotonic time

    // ---- drive: one L298N channel per leg's worm-gear motor
    virtual void set_drive(Leg leg, double duty) = 0;       // -1 .. 1 as wired (the controller applies motor_pol)
    virtual long drive_encoder(Leg leg) const = 0;          // counts as wired (the controller applies enc_pol)
    virtual double motor_current_a(Leg leg) const = 0;      // |current| from the sense resistor
    virtual double motor_temp_c(Leg leg) const = 0;         // NTC on the motor can

    // ---- swivel: servo pulse width per leg (0 = no pulses: the servo is limp)
    virtual void set_servo_us(Leg leg, double us) = 0;
    virtual bool swivel_switch(Leg leg, int pos) const = 0; // P09 A3144: pos 0 -> pod at 0 deg, 1 -> pod at 90 deg

    // ---- crossing sensors: P08 49E pair per leg, volts (2.5 V = no field)
    virtual double hall_v(Leg leg, int ic) const = 0;       // ic 0 = A, 1 = B

    // ---- forklift: NEMA 17 on a T8 lead screw (stage 1), 1:2 rack-pinion (stage 2 = tines). Open loop.
    virtual void fork_move_to_steps(long steps, double max_steps_per_s) = 0;
    virtual long fork_steps() const = 0;                    // steps issued so far (the driver's position)
    virtual void fork_set_zero() = 0;                       // after homing on the home switch
    virtual bool fork_home_switch() const = 0;              // KW4-3Z-3 at the retracted end (raw, may bounce)
    virtual bool fork_max_switch() const = 0;               // KW4-3Z-3 at full reach (raw, may bounce)

    // ---- load cell, power, bus
    virtual double load_cell_raw_g() const = 0;             // TAL220 + HX711 in nominal grams, before calibration
    virtual double supply_v() const = 0;
    virtual bool node_ok(int node) const = 0;               // 1 = H1 leg, 2 = H2 leg, 3 = body
};

}  // namespace rl::control
