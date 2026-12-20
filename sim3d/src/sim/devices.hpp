// sim::devices - models of the robot's real devices, each with an IDEAL and a REALISTIC behaviour.
//
//   IDEAL      cheapest: exact values, instant responses (the motion still comes from the Jolt physics)
//   REALISTIC  what the real parts do: motor current / back-EMF / tolerances, encoder quantisation, servo speed limit +
//              deadband, stepper torque falling with speed, HX711 sampling + noise, Hall hysteresis, switch bounce
//
//   WormMotor   370-size 12 V worm-gear motor (output-referred DC model) + its quadrature Hall encoder
//   Servo       TD-8125MG hobby servo: speed limit, deadband, no position feedback to the controller
//   Stepper     NEMA 17 pull-out torque curve: force available at the tines falls with step rate
//   LoadCell    TAL220 bar + HX711: samples at 10 Hz, ~0.6 g noise, 24-bit counts
//   HallSensor  P08 / P09 crossing sensor: switches on / off at different distances (hysteresis)
//   LimitSwitch KW4-3Z-3: trips near its end of travel with hysteresis and a few ms of contact bounce
// Parameters come from sim3d/config/robot.json ("devices"); values there marked ESTIMATE need measuring.
#pragma once
#include <cstdint>

namespace rl::sim {

enum class Fidelity { Ideal, Realistic };

// small deterministic random source (repeatable runs)
struct Rng {
    uint64_t s = 0x9E3779B97F4A7C15ull;
    double uniform();                       // 0 .. 1
    double gauss();                         // mean 0, sigma 1
};

struct WormMotor {
    // output-referred constants: k = V_supply / no-load speed (N.m/A at the output shaft), R from the stall torque
    double v_supply = 12.0, k = 1.146, r_ohm = 8.6, eff = 0.5, ratio = 90.0, ppr = 11.0;
    double k_tol = 1.0, r_tol = 1.0, pitch_tol = 1.0;    // this unit's manufacturing spread (1 = nominal)
    double drv_v0 = 0.0, drv_ohm = 0.0;                    // H-bridge loss V = v0 + ohm x I (L298N ~1.7 V + 1.1 V/A)
    // state / outputs
    double current = 0, torque = 0;          // A, N.m at the output shaft
    double v_terminal = 0, driver_w = 0;      // voltage at the motor terminals, heat in the driver channel
    double counts = 0;                       // encoder edges (4 x PPR x ratio per output revolution)
    // current and output torque at duty d (-1..1) and output speed w (rad/s)
    void drive(double duty, double w_out, bool with_driver = true);
    void encode(double travel_mm, double pinion_r_mm);   // count the encoder edges for this travel
    long read() const;                                    // what the counter register holds
    double counts_per_mm(double pinion_r_mm) const;
};

struct Servo {
    double speed_dps = 187.5, deadband_deg = 0.2, speed_tol = 1.0;   // pod deg/s (servo 0.16 s / 60 deg through 1:2)
    double cmd = 0, angle = 0;
    void step(double dt, Fidelity f, double load_frac);  // load_frac: drag / torque (slows a loaded servo)
    bool moving() const;
};

struct Stepper {
    double hold_force_n = 27.0;              // usable force at the tines at standstill
    double rps_half = 8.0;                   // shaft speed where the pull-out torque has halved (ESTIMATE, 12 V A4988)
    double steps_per_rev = 1600;             // incl. microsteps
    double force_at(double steps_per_s, Fidelity f) const;
};

struct LoadCell {
    double rate_hz = 10.0, noise_g = 0.6, counts_per_g = 105.0;   // HX711 at 10 SPS, gain 128 on a 5 kg TAL220
    double value_g = 0, last_sample = -1;
    long raw = 0;                             // last 24-bit reading (counts)
    void update(double t, double true_g, Fidelity f, Rng& rng);
};

struct HallSensor {
    double on_mm = 1.5, off_mm = 1.9, offset_mm = 0.0;           // magnet placement tolerance shifts the window
    bool state = false;
    void update(double dx_mm, double dz_mm, Fidelity f);   // offset from the crossing along the rail / up
};

struct LimitSwitch {
    double trip_mm = 0.5, hyst_mm = 0.15, bounce_s = 0.003;
    bool state = false, settled = false;
    double edge_t = -1;
    // travel_to_end_mm: distance from the mechanical end this switch watches
    void update(double t, double travel_to_end_mm, Fidelity f, Rng& rng);
};

}  // namespace rl::sim
