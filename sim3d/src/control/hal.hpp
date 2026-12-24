// control::Hal - the hardware the RackLift5 controller talks to. Nothing else.
//
// Matches the REV O6 all-in-one body board (ASTIK):
//   - Single ESP32-WROOM-32E MCU (no multi-node CAN bus)
//   - 2x DRV8871 H-bridges driving 370-size 12 V worm-gear motors (no hardware current sense pin, no motor NTC;
//     stall is detected via quadrature encoders and temperatures via control::ThermalEstimator)
//   - 2x TD-8125MG servos on PCA9685 (I2C, 6.13 V XL4015 rail); P09 A3144 Hall end-stop switches via MCP23017 (I2C)
//   - 2x P08 49E linear Hall pairs on ESP32 ADC for horizontal crossing centring
//   - 1x NEMA 17 stepper on TMC2209 (UART for IRUN/IHOLD, OTPW/OT thermal flags, StallGuard4) + KW4-3Z-3 limit switches
//   - 1x TAL220 load cell + HX711 (10 SPS)
//   - 4S Li-ion pack (13.2-16.8 V) via 100k/R4 divider
//
// The controller (controller.hpp) only calls this interface, so the same controller code runs against:
//   - sim::SimHal   (sim3d/src/sim/sim_hal.*): Jolt physics + simulated devices, for feasibility checks and demos
//   - ESP32 firmware (later): talking directly to I2C (PCA9685, MCP23017), UART (TMC2209), ADC, GPIO, HX711
// Everything is raw, as the real parts deliver it: wiring may be reversed, switches bounce, sensors are noisy. The
// controller's calibration (control::Calibration) and filtering turn this into usable values.
#pragma once

namespace rl::control {

enum Leg { H1 = 0, H2 = 1 };

// REV O6 on-board digital bus devices checked by node_ok() / BUS-501:
enum BusDevice { DevPca9685 = 1, DevMcp23017 = 2, DevTmc2209 = 3 };

// TMC2209 DRV_STATUS + SG_RESULT read over single-wire UART (REV O6 GPIO16/17).
struct TmcStatus {
    bool uart_ok = true;          // chip answered on UART
    bool otpw = false;            // >= 120 C over-temperature pre-warning
    bool ot = false;              // >= 143 C thermal shutdown (driver output disabled)
    bool stallguard = false;      // StallGuard4 load threshold tripped
    int ot_level_c = 0;           // 0, 120, 143, 150, 157 C flag ladder
    int sg_result = 255;          // 0..510 (higher = lighter mechanical load)
};

class Hal {
public:
    virtual ~Hal() = default;

    virtual double now_s() const = 0;                       // monotonic time

    // ---- drive: one DRV8871 H-bridge per leg's worm-gear motor
    virtual void set_drive(Leg leg, double duty) = 0;       // -1 .. 1 as wired (the controller applies motor_pol)
    virtual long drive_encoder(Leg leg) const = 0;          // counts as wired (the controller applies enc_pol)
    // Optional hardware sensors: return < 0 on REV O6 (DRV8871 has no current pin, motors have no NTC);
    // the controller then uses its encoder-speed motor model and virtual thermal estimator seamlessly.
    virtual double motor_current_a(Leg) const { return -1.0; }
    virtual double motor_temp_c(Leg) const { return -1.0; }

    // ---- swivel: servo pulse width per leg via PCA9685 (0 = no pulses: the servo is limp)
    virtual void set_servo_us(Leg leg, double us) = 0;
    virtual bool swivel_switch(Leg leg, int pos) const = 0; // P09 A3144 (via MCP23017): pos 0 -> 0 deg, 1 -> 90 deg

    // ---- crossing sensors: P08 49E pair per leg, volts (2.5 V = no field)
    virtual double hall_v(Leg leg, int ic) const = 0;       // ic 0 = A, 1 = B

    // ---- forklift: NEMA 17 on TMC2209 (T8 lead screw, 1:2 stage = tines).
    virtual void fork_move_to_steps(long steps, double max_steps_per_s) = 0;
    virtual long fork_steps() const = 0;                    // steps issued so far (the driver's position)
    virtual void fork_set_zero() = 0;                       // after homing on the home switch
    virtual void fork_set_current(double run_a, double hold_a) = 0;   // TMC2209 IRUN / IHOLD (RMS per coil) over UART
    virtual TmcStatus tmc_status() const { return TmcStatus{}; }      // TMC2209 UART temperature flags + StallGuard
    virtual bool fork_home_switch() const = 0;              // KW4-3Z-3 at the retracted end (raw, may bounce)
    virtual bool fork_max_switch() const = 0;               // KW4-3Z-3 at full reach (raw, may bounce)

    // ---- load cell, power, on-board I2C / UART buses
    virtual double load_cell_raw_g() const = 0;             // TAL220 + HX711 in nominal grams, before calibration
    virtual double supply_v() const = 0;                    // 4S VBAT via 100k/R4 divider
    virtual bool node_ok(int dev) const = 0;                // BusDevice: 1 = PCA9685 (I2C), 2 = MCP23017 (I2C), 3 = TMC2209 (UART)
};

}  // namespace rl::control
