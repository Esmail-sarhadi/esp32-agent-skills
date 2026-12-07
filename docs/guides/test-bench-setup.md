# Test Bench Setup

This guide wires a physical bench behind the HIL API. Until the steps here
are completed and recorded, every adapter stays at `validation:
unverified` and no result may be called hardware-validated.

## What a bench needs

| Capability | Purpose | Example equipment |
|---|---|---|
| power | Switch DUT supply with a bounded duration | USB relay, MOSFET high-side switch, programmable PSU |
| reset | Hard reset and bootloader entry | Wired RESET/BOOT control, USB-serial DTR/RTS |
| serial | Capture UART0 output | USB-UART adapter on TX/RX/GND |
| gpio | Drive inputs, read outputs | Level-shifted buffer; never wire 5 V to ESP32 GPIO |
| adc | Measure analog voltages | Calibrated DMM or external ADC; ESP32 ADC is not a reference instrument |
| measurements | Sensor readings | The actual sensor under test, plus an independent reference where possible |
| stimulus | Known inputs | Bench supply, signal generator, reference load |

The controller owns the bench; the DUT is the ESP32 under test. Do not
implement the controller and the DUT in the same firmware.

## Wiring rules

- Level-shift or divide anything above 3.3 V. ESP32 GPIO is not 5 V
  tolerant unless the exact device documentation says so.
- Series-resistor and clamp every external input you drive; a misconfigured
  output must not be able to destroy the DUT.
- Power the DUT through the switchable rail only. The controller must be
  able to cut power without the DUT's cooperation.
- Keep the UART ground reference solid; capture RX before the DUT's TX pin
  passes through any buffer you cannot observe.
- For current measurements, prefer an inline shunt with a differential
  amplifier or a dedicated power monitor over a series DMM.
- Label every cable you add. A bench that only one person can reproduce is
  not evidence.

## Software shape

Two supported paths, same protocol:

1. **Bench agent** (recommended): a small service on the bench machine
   speaking the line protocol in
   [../architecture/physical-adapters.md](../architecture/physical-adapters.md).
   The HIL side uses `RemoteController` (or the
   `RaspberryPiController`/`Esp32Controller` subclasses).
2. **In-process adapter**: implement the `Controller` interface
   (`hil/controllers/base.py`) directly on the machine wired to the bench.

Either way the safety policy runs twice: once in the adapter before any
request leaves the machine, and once inside the bench agent before any
equipment acts.

## First bring-up checklist

1. Profile the board: `boards/<devkit>.json` with every wired pin declared
   (see [adding-a-new-board.md](adding-a-new-board.md)). Undeclared pins
   are refused — that is the point, not an obstacle.
2. Verify power: enable for 2 s, confirm DUT boots, confirm the deadline
   auto-off actually cuts the rail.
3. Verify reset: hard reset produces the serial banner; bootloader entry
   produces the ROM message.
4. Verify serial capture: the raw tail shows in `serial_logs`.
5. Run `boot-banner` as a job and confirm the evidence record says
   `evidence_level: bench`, `flash: completed`, `hardware: performed`.
6. Trip the emergency stop deliberately and confirm everything after it
   is refused until cleared by a human.

## Recording the bench

- Keep the bench description (equipment, serial numbers, calibration
  dates, wiring photo or diagram) next to your evidence directory.
- Log instrument uncertainty when a measurement's pass/fail depends on it.
- One bench, one controller id. If two people share the bench, use the
  resource lock (`CONFLICT` responses) instead of scheduling by chat.

No bench in this repository has completed these steps: the adapters are
shipped explicitly `unverified`. When yours passes bring-up, record it in
your evidence and update your adapter's validation status — not this
repository's, unless you have the data to prove it.
