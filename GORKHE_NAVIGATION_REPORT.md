# GORKHE Rover — Navigation and Motion Report

## Current capability

- Firmware contains generic direction/PWM code and backend command validation,
  but all motor driver input/enable GPIO definitions remain `-1`.
- The motor driver model, motor voltage/stall current, wiring, and available
  battery/current budget are not known. Backend telemetry/configuration gates
  therefore keep motion unavailable.
- A persistent requested default PWM percentage can be changed through
  backend/dashboard and selected deterministic intents. This is a requested
  control value only; it is not measured wheel speed and does not actuate
  motors.
- HC-SR04 code reports bounded distance samples and raw IR inputs. Sensor
  module type, voltage compatibility, polarity, and physical orientation are
  not confirmed. No line-following, obstacle avoidance, sensor fusion, mission
  planner, odometry, or completed-mission acknowledgement is implemented.
- Servo left/center/right commands remain gated on controller availability,
  servo model, and power confirmation. No startup movement or automatic scan
  is enabled.
- Voice uses the existing command parser for supported deterministic intents;
  all robot action safety gates continue to apply. AI tools are read-only.

## Safety and verification boundary

- Emergency-stop and heartbeat behavior have software tests, but no physical
  motor-stop effectiveness test has been performed.
- No motor, servo, or wheel has been moved by this audit.
- Backend speed configuration does not override motor GPIO/specification
  confirmation and is not proof of actual motor speed.
- No hardware-dependent behavior should be enabled based only on simulated
  telemetry, a successful build, or configured pins.

## Required physical information and tests

1. Identify the motor driver by its actual board markings and documentation;
   verify logic voltage, motor supply range, continuous/stall current, thermal
   limits, and output arrangement for four motors.
2. Record motor model/rated voltage/stall current and battery chemistry,
   cell configuration, voltage range, capacity, discharge rating, regulator
   outputs, fuses, and wire ratings. These values are currently unknown.
3. Confirm driver-to-motor outputs and proposed GPIO mapping with power
   disconnected. Do not select or assign GPIOs by assumption.
4. Verify common ground, separate motor/logic power as appropriate, and
   ESP32-safe logic levels. Do not power motors from GPIO.
5. Test the physical emergency-stop path with wheels lifted and power current
   limited only after driver, wiring, power, and pin mapping are reviewed.
6. Validate sensor type, mounting, output voltage, active polarity, valid
   distance readings, timeout behavior, and freshness before considering
   closed-loop or autonomous control.
7. Test a single explicit motion at low requested PWM with an operator
   present and immediate stop access only after all prior checks pass.

## Sources

- `firmware/s3/include/config.h`
- `firmware/s3/src/main.cpp`
- `backend/app/robot.py`
- `backend/app/intents.py`
- `backend/app/control_center.py`
- `backend/app/hardware.py`
- `backend/tests/test_robot.py`
- `backend/tests/test_api.py`
- `GORKHE_HARDWARE_VALIDATION_CHECKLIST.md`
