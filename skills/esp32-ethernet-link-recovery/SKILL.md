---
name: esp32-ethernet-link-recovery
description: Use when reviewing or implementing esp32 ethernet link recovery on an ESP32 target., including target-specific constraints and repeatable validation steps.
license: MIT
---

# Esp32 Ethernet Link Recovery

## Purpose
A repeatable engineering method for esp32 ethernet link recovery on ESP32 products. This guidance does not replace exact SoC/module datasheets, board schematics, component datasheets, applicable standards or physical measurement.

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
- Esp32 Ethernet Link Recovery: verify behavior against exact target and component revisions.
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

## Static IPv4 can miss the initial gratuitous ARP — ESP-IDF #19510 (2026-11-27)

An open report describes an Ethernet static-address startup path observed when moving from **ESP-IDF v5.3.1 to v6.1**. With the DHCP ARP-check option enabled, a static IPv4 interface may not emit the initial gratuitous ARP after link-up. The reporter observed the first successful ping move from seconds to around the 60-second periodic GARP interval; packet capture of the exact timing is still pending.

The reported configuration is:

- **CONFIG_LWIP_DHCP_DOES_ARP_CHECK=y**
- **CONFIG_LWIP_ESP_GRATUITOUS_ARP=y**
- **CONFIG_LWIP_GARP_TMR_INTERVAL=60**
- DHCP client stopped and a static address installed with **esp_netif_set_ip_info()**.

The issue author's source analysis traces the interaction: simple DHCP ARP checking sets **LWIP_DHCP_DOES_ACD_CHECK**, which enables **LWIP_ACD**; **netif_issue_reports()** then compiles out the initial GARP, while the static-IP path does not start ACD. The author also notes that related code exists in v5.4, so the reported v5.3.1-to-v6.1 timing change should not be generalized without a controlled comparison.

### Diagnostic and safety boundary

Capture from Ethernet link-up through the first periodic GARP. Compare v5.3.1 and v6.1 with the same PHY, static address and Kconfig. Record whether the ARP is absent at the MAC, driver or lwIP netif layer.

Do not disable DHCP ARP checking as a blanket workaround: it changes duplicate-address detection for DHCP clients and is not shown to fix the static-IP path. No upstream fix or packet-capture confirmation was available at this scan.

Reference: https://github.com/espressif/esp-idf/issues/19510

