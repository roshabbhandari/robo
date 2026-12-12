# GORKHE Rover — Power Architecture

## Status

This is a safe design outline, not a verified power schematic. No battery
chemistry, cell count, nominal voltage, capacity, regulator rating, motor
stall current, servo current, camera board variant, or amplifier-board rating
was available. Do not select or connect a battery based on assumptions.

## Proposed power domains

```text
Battery / external source (chemistry and voltage TBD)
  ├─ Regulated logic supply compatible with the exact ESP32-S3 board
  │    └─ ESP32-S3 + 3.3 V logic sensors (within board regulator limits)
  ├─ Separate regulated servo supply (nominal 5 V only if servo datasheet allows)
  ├─ Motor supply matched to the identified driver and four motors
  ├─ MAX98357A VIN supply matched to the exact amplifier module
  └─ ESP32-CAM supply matched to the exact camera board

All signal-connected domains: common ground reference.
Keep high motor/speaker current paths out of the ESP32 logic supply and GPIO.
```

Independent regulators and grounds must be laid out so motor current spikes
do not reset or destabilize the controller. Determine supply, conductor, fuse,
connector, and regulator ratings from measured load and manufacturer data;
no current or wire-gauge values are invented here. Use protection and
decoupling recommended by the actual modules.

## Device-specific requirements

| Device | Power / signal requirement | Required verification |
|---|---|---|
| ESP32-S3 N16R8 | Board input must match the exact DevKit/module method. GPIO logic is 3.3 V. | Confirm marking, input source, regulator limits, and memory profile. Do not power motors/servo from the board regulator. |
| INMP441 | User plan: VDD 3.3 V, GND common. | Confirm module pinout and operating supply; do not apply 5 V. |
| MAX98357A | VIN is module-specific (often 5 V); GND common; I2S logic from GPIO. | Verify board VIN range and current. SPK+ and SPK- are bridge outputs; never connect either to GND or another amplifier output. |
| Servo | User plan: external regulated 5 V, signal GPIO6, common ground. | Confirm actual servo voltage and stall current, supply capacity, polarity, and ground before enabling confirmation flags. |
| HC-SR04 | User plan: 5 V VCC, common GND, TRIG GPIO15. | ECHO at 5 V must not reach GPIO16 directly. Verify divider output stays within ESP32-S3 input limits under worst supply/tolerance. |
| DHT11 | User plan: 3.3 V and GPIO5. | Check if the installed module has a DATA pull-up; a bare sensor may require a pull-up selected from its datasheet. |
| IR modules | Supply depends on the installed module. GPIO17/18 inputs must be <=3.3 V. | Identify sensor board and output stage; use a level shifter/divider if output can exceed 3.3 V. |
| OLED/TFT/touch | Supply depends on the actual module. GPIO logic is 3.3 V. | Verify module power/logic ratings, backlight current, and whether level shifting is built in. |
| ESP32-CAM | User plan says regulated 5 V according to board. | Identify exact variant and regulator/current requirements before powering. |
| Motor driver / four motors | Separate motor supply matched to identified driver and motor ratings. | Obtain driver continuous/peak current limits and each motor’s rated/stall current. Check combined load, heat, reverse protection, and wiring. |

### HC-SR04 divider

The proposed resistor arrangement is:

```text
HC-SR04 ECHO ── 1.2 kΩ ──┬── GPIO16
                         └── 2 kΩ ── GND
```

Its ideal ratio is `2 / (1.2 + 2) = 0.625`, or about **3.125 V from a 5.0 V
ECHO signal**. At a 5.25 V source it would be about 3.28 V before resistor
tolerances. Measure at GPIO16 and ensure adequate margin; use a suitable
level translator or adjust the divider if the worst-case voltage is too high.
Never wire ECHO directly to GPIO16.

## Grounding and separation

- Use a common reference ground for the ESP32-S3 and every signal-connected
  sensor, amplifier, servo, camera, and driver.
- Route motor and speaker current returns separately from sensitive sensor and
  controller paths, joining at an appropriately designed supply return.
- Do not connect motor leads to ESP32 GPIO. Do not connect speaker outputs to
  ground.
- Keep exposed signal voltages within the ESP32-S3 3.3 V logic limits.
- Add a fuse/protection device only after determining safe ratings for the
  battery, wiring, connectors, driver, and loads.

## Unknowns blocking a final schematic

1. Battery chemistry, cell count, voltage range, capacity, discharge rating.
2. Exact ESP32-S3 board/module marking and allowed power input.
3. Motor driver model, input logic levels, current limits, cooling, and output
   terminal mapping.
4. Four motor rated voltage/current and stall current.
5. Servo model and stall current.
6. MAX98357A breakout VIN/current rating and speaker impedance/rating.
7. ESP32-CAM variant and current demand.
8. Sensor/display breakout versions, pull-ups, and voltage-level circuitry.
