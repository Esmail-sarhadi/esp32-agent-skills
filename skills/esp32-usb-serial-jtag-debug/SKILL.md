---
name: esp32-usb-serial-jtag-debug
description: Use when reviewing or implementing esp32 usb serial jtag debug on an ESP32 target.
license: MIT
---

# Esp32 Usb Serial Jtag Debug

## Purpose
A repeatable engineering method for esp32 usb serial jtag debug on ESP32 products. This guidance does not replace exact SoC/module datasheets, board schematics, component datasheets, applicable standards or physical measurement.

## Required context
- Exact ESP32 SoC, module/package, board revision and schematic.
- Framework/toolchain and version (ESP-IDF, Arduino-ESP32 or PlatformIO).
- Component part numbers, wiring, electrical ratings and environment.
- Relevant source, configuration, logs, build artifacts and firmware revision.
- Product requirements, failure behavior, deployment constraints and test equipment.

## Procedure
1. Identify exact target, board, framework/toolchain versions and project configuration.
2. Read target-specific Espressif documentation, datasheets, errata and component documentation; record revision and applicability.
3. Inspect source, Kconfig/sdkconfig, partition table, board definitions and resolved dependency versions.
4. Map relevant constraints and budgets: pins, timing, CPU, stack, heap, flash, bandwidth, power, thermal and RF.
5. Analyze startup, reset, disconnect, malformed input, resource exhaustion, power loss and recovery paths.
6. Propose bounded changes with explicit ownership, range checks, timeouts, state transitions and observable errors.
7. Run relevant checkers, host tests and target builds; state what requires physical hardware.
8. Report findings with severity, evidence, affected conditions, mitigation, test results and residual uncertainty.

## Domain checklist
- Esp32 Usb Serial Jtag Debug: verify behavior against exact target and component revisions.
- Check normal operation, boundary values, invalid configuration and failure recovery.
- Check compatibility with the pinned SDK/framework and dependency graph.
- Record measurable budgets and margins; do not substitute estimates for measurements.
- Ensure logs identify failure causes without exposing credentials or private data.
- Separate silicon capability from module wiring and board-level implementation.

## Safety and security
- Never invent GPIO capabilities, voltage tolerance, radio limits, memory capacity or peripheral availability.
- Never disable brownout detection, watchdogs, TLS verification or security controls to hide a defect.
- Never treat an ESP32 as a safety-rated controller or replacement for independent protective hardware.
- Keep credentials, private keys and sensitive device telemetry out of source, logs and examples.
- Treat eFuse, secure-boot, flash-encryption and production provisioning as irreversible/human-approved operations.
- A successful build does not prove electrical, RF, EMC, thermal or field reliability.

## Validation matrix
| Level | Evidence | Limitation |
|---|---|---|
| Static | Source/configuration checks and cited constraints | Cannot prove runtime behavior |
| Host | Deterministic parser/state/budget tests | Does not emulate silicon or electrical behavior |
| Build | Pinned SDK/toolchain build and artifact metadata | Does not prove board wiring or peripheral operation |
| Hardware | Named board, wiring, instruments, conditions and logs | Applies only to tested configuration |

## Deliverable
Return target/version scope, confirmed facts and unknowns, ranked findings, evidence references, remediation, rollback considerations, exact commands and test outcomes, plus hardware-only validation still required.

## References
- ESP-IDF programming guide: https://docs.espressif.com/projects/esp-idf/en/stable/
- Espressif technical documents: https://www.espressif.com/en/support/documents/technical-documents
- ESP-IDF component registry: https://components.espressif.com/

## ESP32-S31 USB-Serial-JTAG IN endpoint can remain wedged after EN reset — ESP-IDF #19509 (2026-11-27)

An open report for **ESP32-S31 preview**, **ESP-IDF v6.1**, Linux cdc_acm and the USB-Serial-JTAG console describes normal re-enumeration after EN reset or power-on but zero application output. The application continues running. A host-side USB bus reset does not recover the endpoint; the reporter says a DTR/RTS reset sequence that avoids re-enumeration is not affected.

The reported dead state includes:

- **serial_in_ep_data_free = 0**
- **in_ep1_st = idle**, write address zero
- **SERIAL_IN_EMPTY** is not asserted while the host continues sending IN tokens
- The driver waits for SERIAL_IN_EMPTY, so both the driver and VFS paths can wait indefinitely.

The reporter's diagnostic register write **wr_done = 1** restored data_free and output in 5/5 EN-reset runs. This is an issue-reporter workaround, **not an Espressif-confirmed fix or a production-safe register recipe**. Do not hard-code the raw register address or write sequence into a product without a reviewed target-specific driver fix.

### Validation

Compare cold power-on, EN reset, DTR/RTS reset, host bus reset and ROM download mode. Capture the endpoint state through built-in JTAG before attempting recovery. Verify output after usb_serial_jtag_driver_install() and before/after the first write. Record the exact S31 revision, module, IDF commit, host kernel and USB topology.

Reference: https://github.com/espressif/esp-idf/issues/19509 and https://docs.espressif.com/projects/esp-idf/en/release-v6.1/esp32s31/api-guides/usb-serial-jtag-console.html

