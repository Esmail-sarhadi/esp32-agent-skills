# Field issue research: recurring ESP32 failure patterns

Research date: 2026-11-07

## Scope and evidence standard

This expansion is based on recurring symptom clusters found in Espressif documentation, public ESP-IDF/Arduino-ESP32/ESPHome issue trackers and troubleshooting searches. Search result frequency is not a verified Google search-volume ranking. Public issue reports are treated as incident evidence for the reporter's exact hardware/software tuple, not as proof of a universal defect or confirmed root cause.

## Observed problem clusters

| Cluster | Recurring user-visible symptom | Engineering response added |
|---|---|---|
| Wi-Fi lifecycle | Authentication loops, disconnect reasons, link-up without IP/DNS, stale sessions | Reason-code forensics, credential recovery, event/IP lifecycle and provisioning recovery |
| Radio coexistence | BLE scan misses, Wi-Fi watchdogs, C6 Wi-Fi/802.15.4 starvation | Version-pinned coexistence regression matrix and long-duration RF soak |
| Power/reset | Brownout on RF or actuator events, ambiguous reset cause, unsafe outputs during reset | Rail transient measurement, reset classification and safe actuator defaults |
| Crash/memory | Guru Meditation, invalid backtrace, stack overflow, heap corruption | ELF-matched symbolication, stack watermark and allocation forensics |
| Storage/update | NVS no-free-pages, flash wear, OTA rollback, image/partition mismatch, power loss | Safe migration, write-rate budget, pending-verify qualification and fault injection |
| Low power | Immediate deep-sleep wake, missed timer wake, Wi-Fi latency after power save | Wake-source electrical review and measured latency/current qualification |
| Serial/fieldbus | Upload timeout, blank logs, UART overflow, RS485 truncation, Modbus timing and map errors | USB/UART path audit, direction timing, frame-gap validation and typed register mapping |
| Network security | TLS failure after sleep, SNI/time mismatch, DNS stale cache, MQTT duplicates | TLS time/SNI diagnostics, resolver lifecycle and idempotent MQTT session recovery |
| Peripheral reliability | I2C bus stuck, PSRAM/DMA capability mismatch, ADC2/Wi-Fi conflict, GPIO strap loading | Bus recovery, capability-aware allocation, target-specific ADC arbitration and boot strap audit |
| Engineering process | Regressions after SDK/controller updates, missing field evidence | Version bisect and minimal crash telemetry record |

## Primary sources consulted

### Espressif documentation
- Fatal errors, panic, watchdog, brownout, stack and heap checks: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/fatal-errors.html
- ESP-IDF error code reference: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/error-codes.html
- Wi-Fi programming guide: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/wifi.html
- Radio coexistence: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/coexist.html
- NVS: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/storage/nvs_flash.html
- OTA and rollback: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/system/ota.html
- Sleep modes: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/system/sleep_modes.html
- UART: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/peripherals/uart.html
- ESP-Modbus protocol aspects: https://docs.espressif.com/projects/esp-modbus/en/main/esp32/modbus_protocol_aspects.html

### Public issue reports (reporter-specific evidence)
- ESP-IDF #19306: ESP32-C6 Wi-Fi/802.15.4 receive stall reported after BLE idle; workaround is reporter-verified, root-cause mechanism is explicitly a hypothesis: https://github.com/espressif/esp-idf/issues/19306
- ESP-IDF #18838: Wi-Fi/802.15.4 coexistence stuck while a frequency-switch poll appears to spin: https://github.com/espressif/esp-idf/issues/18838
- ESP-IDF #18931: BLE scan behavior regression reported under Wi-Fi coexistence: https://github.com/espressif/esp-idf/issues/18931
- ESP-IDF #6743: Wi-Fi task watchdog under load/coexistence: https://github.com/espressif/esp-idf/issues/6743
- ESP-IDF #18702: Wi-Fi authentication retry loop after AP password change: https://github.com/espressif/esp-idf/issues/18702
- ESP-IDF #13598: Wi-Fi transmit path blocked after a specific BLE scan/software reset sequence on classic ESP32: https://github.com/espressif/esp-idf/issues/13598
- ESPHome #19803: ESP32-S3 deep-sleep timer wake reliability report: https://github.com/esphome/esphome/issues/19803
- ESPHome #9850: immediate wake from configured deep-sleep pin: https://github.com/esphome/esphome/issues/9850
- ESPHome #17180: Modbus RTU device interoperability issue after inter-frame delay change: https://github.com/esphome/esphome/issues/17180
- Arduino-ESP32 #440: classic ESP32 ADC2/Wi-Fi limitation: https://github.com/espressif/arduino-esp32/issues/440
- Arduino-ESP32 troubleshooting: flashing timeout, boot mode, cable and serial path: https://github.com/espressif/arduino-esp32/blob/master/docs/en/troubleshooting.rst

## Interpretation and limits

- The search identifies recurring *problem classes*, not statistically validated query rankings or population incidence.
- Upstream issues can be open, version-specific, board-specific or unresolved. Their workaround must not be copied blindly.
- Skills instruct agents to freeze the target/version tuple, preserve raw evidence, isolate a reproducer, test competing hypotheses and separate host tests from hardware qualification.
- Hardware/RF/power/EMC and safety claims still require the actual board, instruments and applicable standards.


## Follow-up research: runtime, storage and security edge cases

Research date: 2026-11-10

This wave targets narrow failure modes surfaced in current upstream reports and Espressif advisories. Reports are configuration-specific evidence, not proof that every ESP32 target is affected.

| Evidence | Engineering risk | Added skill |
|---|---|---|
| ESP-IDF external RAM guide: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/external-ram.html | PSRAM-backed task stacks and buffers may be inaccessible during cache-disabled flash operations or deep-sleep transitions | esp32-psram-stack-flash-boundary |
| Fatal error guide: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/fatal-errors.html | IRAM-safe ISR paths must not call flash-resident code or access inaccessible data while cache is disabled | esp32-flash-cache-disabled-isr-audit |
| ESP-IDF #19403: https://github.com/espressif/esp-idf/issues/19403 | Reported wear-leveling page-edge access can cause silent data loss in a specific implementation path | esp32-wear-leveling-page-boundary-integrity |
| ESP-IDF #19400: https://github.com/espressif/esp-idf/issues/19400 | Reported interaction between ISR and task timer dispatch may lose or fail to re-arm timer events | esp32-esp-timer-isr-task-race-audit |
| ESP-IDF #19378: https://github.com/espressif/esp-idf/issues/19378 | Non-blocking TLS/select state may fail to progress after timeout in a reported configuration | esp32-tls-nonblocking-select-recovery |
| ESP32-C5 advisory: https://documentation.espressif.com/AR2025-008_ESP32-C5_Series_Chips_Bug_Advisory_EN.html | Version-scoped PSRAM reset, crypto alignment and sleep coexistence defects require exact affected/fixed commit checks | esp32-c5-psram-crypto-alignment-qualification; esp32-c5-reset-psram-ota-rollback-interaction |
| ESP-IDF #19409: https://github.com/espressif/esp-idf/issues/19409 | EAP-TLS reauthentication can stall critical Wi-Fi processing on a reported setup | esp32-wifi-eap-tls-reauth-starvation |
| ESP-IDF #19405: https://github.com/espressif/esp-idf/issues/19405 | ESP-NOW TX queue ownership problems can wedge transmit and exhaust buffers | esp32-espnow-tx-queue-ownership |
| ESP-IDF #19402: https://github.com/espressif/esp-idf/issues/19402 | SDMMC teardown and mutex lifetime can create priority/lifecycle deadlocks | esp32-sdmmc-host-lifecycle-lock-order |
| ESP-IDF #19395: https://github.com/espressif/esp-idf/issues/19395 | RGB panel scan-out needs explicit recovery and bandwidth qualification under concurrent memory load | esp32-rgb-panel-bounce-buffer-recovery |
| ESP-IDF security advisories: https://github.com/espressif/esp-idf/security/advisories | Product exposure requires component, version, commit, target and configuration matching against SBOM/build provenance | esp32-security-advisory-version-triage |

Issue titles and descriptions are used to derive testable investigation scenarios. No Google search-volume ranking is claimed. Security exposure and silicon errata must be checked against the exact firmware dependency graph, affected version range and target revision before deciding impact.


## Follow-up research: cryptographic streaming, OTA retries and concurrency

Research date: 2026-11-11

The following reports were opened or updated between 2026-11-05 and 2026-11-11. They are incident evidence tied to the stated target/version tuple, not universal defects. Issue status was checked on 2026-11-11; recheck before using a workaround in a production release.

| Source | Target and version reported | Symptom / evidence | Engineering action and evidence limit |
|---|---|---|---|
| ESP-IDF #19406: https://github.com/espressif/esp-idf/issues/19406 | release/v5.5, v5.5.x tags; originally reproduced on ESP32-C6 and classic ESP32 with CONFIG_MBEDTLS_HARDWARE_AES=y | Multipart AES-GCM updates with non-16-byte chunk lengths can produce wrong plaintext and tag. The report gives a deterministic 381-byte failing chunk and 368-byte aligned control. | Added esp32-aes-gcm-multipart-stream-integrity. Reporter identifies fixes on master, v6.0 and v6.1; no v5.5 backport was present at filing. Verify the actual branch and hardware AES path. |
| ESP-IDF #19413: https://github.com/espressif/esp-idf/issues/19413 | ESP32-C6 rev v0.2, ESP-IDF v6.0.1 and master commit de1e5035b5; Waveshare ESP32-C6-LCD-1.3 | After a failed otadata write, a retry of esp_ota_mark_app_valid_cancel_rollback() reportedly returns ESP_OK although the running app is not valid and is not the next boot target. The reporter has not observed it on-device; the suggested reproducer injects one failed write. | Extended OTA rollback qualification with readback of running partition state and boot partition. Open issue; the readback is reporter-proposed defensive handling, not an upstream fix. |
| ESP-IDF #19411: https://github.com/espressif/esp-idf/issues/19411 | ESP32-S3 rev v0.2, 2 MB PSRAM; IDF v5.5.4, v5.5.6 and master commit 0e6b480f85 | A PSRAM-resident pthread_once_t may skip the initializer if external-RAM compare-and-set returns false while external_ram_cas_lock is busy. | Extended PSRAM allocation audit. Keep once-control in internal DRAM on the reported combination until the upstream issue is resolved; validate dual-core contention on target. |
| ESP-IDF #19408 and #19409: https://github.com/espressif/esp-idf/issues/19408 ; https://github.com/espressif/esp-idf/issues/19409 | ESP32-S3 and ESP32-C5, ESP-IDF v6.1 development build v6.1-830-g0eddff3320f, WPA2-Enterprise EAP-TLS | One report describes a retransmitted 424-byte EAP-TLS fragment being treated as new input after a 1408-byte message; another measures about 887 ms of Wi-Fi task blocking during TLS processing. | Extended the existing EAP-TLS skill. The relationship between the two failure reports and disconnect reason 23 is not established; test duplicate-fragment handling and driver latency separately. |
| ESP-IDF #19399: https://github.com/espressif/esp-idf/issues/19399 | ESP32-C6FH4 rev v0.2 / M5Stack NanoC6; v5.5.6 versus v5.5.4 libphy | Wi-Fi scans reportedly return no APs on v5.5.6 while v5.5.4 connects reliably with the same board/AP. Plain ESP-IDF minimal example reproduction was not yet supplied. | Needs further investigation; do not generalize to all C6 boards or blame application code before an ESP-IDF-only reproduction. |
| ESP-IDF #19394: https://github.com/espressif/esp-idf/issues/19394 | ESP32-P4 rev v3.2, ESP-IDF v6.1, custom board using TPS62825 external DC-DC | Deep-sleep timer wake reportedly hangs before second-stage boot when the external regulator actively discharges its output while disabled. | Hardware-specific power sequencing case. Needs oscilloscope/current measurements and Espressif confirmation before adopting the proposed register workaround. |
| ESP-IDF #19370: https://github.com/espressif/esp-idf/issues/19370 | ESP32-C5 rev v1.2, ESP-IDF v6.0.2 | Security 2 SRP salt may lose a leading zero byte; the reporter measured 11 affected generations in 2,000 (~1/256) and identifies a caller-side heap over-read. | High-priority security triage; issue status was Reviewing. Verify upstream fix and exact call path before declaring exposure. |
| ESP-IDF #19377: https://github.com/espressif/esp-idf/issues/19377 | ESP32-S31, ESP-IDF v6.1, Korvo-1 | BLE scan with BR/EDR A2DP source plus Wi-Fi reportedly triggers a BTDM NULL dereference; issue is In Progress. | Keep the exact coexistence tuple and firmware library provenance; hardware/stack qualification required. |
| ESP-IDF #19414: https://github.com/espressif/esp-idf/issues/19414 | ESP32-C5 rev v1.2, ESP-IDF v6.1, secured NAN NDP | Follow-up messages from the same phone reportedly stop arriving after a secured NDP ends; open service works and NAN stop/start or reset clears it. | Newly filed on 2026-11-11; needs maintainer response and a minimal reproducer before skill creation. |
| Arduino-ESP32 #13096: https://github.com/espressif/arduino-esp32/issues/13096 | ESP32-S3, latest master, Windows 11 + WSL2 | HWCDC connection reportedly becomes inactive after a settings save taking about 1200 ms; issue is awaiting triage. | Track against the referenced PR #13048; isolate host/USB handoff and firmware blocking before treating it as a general USB CDC regression. |
| PlatformIO #1792: https://github.com/platformio/platform-espressif32/issues/1792 | DFRobot FireBeetle 2 16 MB board configuration | Flash-size/partition-size confusion was reported on 2026-11-04 and closed on 2026-11-06. | No new unresolved PlatformIO issue in the scanned window warranted a new skill. |

## Release and advisory watch

- ESP-IDF v5.5.6 was published on 2026-10-16. Its release notes include Wi-Fi supplicant security updates and other bug fixes; it does not establish that every open v5.5.6 issue is fixed. https://github.com/espressif/esp-idf/releases/tag/v5.5.6
- Espressif AR2026-008 marks the ESP-IDF v5.2 release branch end-of-life; the advisory was published 2026-09-15. New production work should use a supported branch and verify the support policy. https://www.espressif.com/en/support/documents/advisories
- Arduino-ESP32's latest stable release visible in the release list on 2026-11-11 was 3.3.12 (based on ESP-IDF v5.5.5, published 2026-09-18); 4.0.0-RC1 is a pre-release based on ESP-IDF v6.1 (published 2026-09-23). The release list did not show a final 4.0.0 tag on 2026-11-11. https://github.com/espressif/arduino-esp32/releases
- Espressif AR2026-006 remains relevant to ECDSA Secure Boot on ESP32-H2/C5/C61/P4/S31 affected revisions. The advisory says no software fix is available for affected ROM verification, recommends RSA-based Secure Boot where supported, and states application-layer ECDSA verification/OTA is not affected. https://documentation.espressif.com/AR2026-006_Security_Advisory_Concerning_ECDSA_Secure_Boot_Issue_in_ESP32-H2_ESP32-C5_ESP32-C61_ESP32-P4_ESP32-S31_EN.html

No Google search-volume or popularity ranking is claimed. Open user reports remain version- and target-scoped until reproduced or confirmed by maintainers.

## Follow-up research: ESP-IDF security advisories and fresh issue reports

Research date: 2026-11-11. Advisory versions and release availability below were checked against Espressif's GitHub Security Advisories and release list on this date.

| Source | Scope and preconditions | Severity / versions | Action and evidence limit |
|---|---|---|---|
| GHSA-49x8-xqjg-2pjg: https://github.com/espressif/esp-idf/security/advisories/GHSA-49x8-xqjg-2pjg | ESP-TEE on ESP32-C5/C6/C61/H2; unvalidated REE stack pointer is used before switching to trusted TEE stack on ecall and interrupt entry. Requires local code execution in REE. | Critical 9.3; affected v5.5.5, v6.0.3, v6.1; fixed v5.5.6, v6.0.4 and v6.1.1. | Added esp32-tee-privilege-switch-boundary-audit. No runtime workaround. On 2026-11-11 v6.0.4/v6.1.1 were listed as pending; inspect component presence and exact commit. |
| GHSA-ch63-jxm5-vmvf: https://github.com/espressif/esp-idf/security/advisories/GHSA-ch63-jxm5-vmvf | lwIP cached DNS lookup writes multiple cached A/AAAA records through a single ip_addr_t output when CONFIG_LWIP_DNS_MAX_HOST_IP > 1. Trigger is a later cache hit, not the first network lookup. | High 7.4; affected v5.2.3–5.2.8, v5.3.2–5.3.6, v5.4.0–5.4.4, v5.5.0–5.5.5, v6.0.0–6.0.2. | Added esp32-lwip-dns-cache-multi-address-bounds. v5.5.6 and v6.0.3 are fixed; v5.3.7/v5.4.5 pending; v5.2 EOL has no fix. Keep the setting at its default of 1 until patched. Stack protection detects but does not prevent the overwrite. |
| GHSA-rjvf-fxv5-x87j: https://github.com/espressif/esp-idf/security/advisories/GHSA-rjvf-fxv5-x87j | BLE Mesh GATT read, Bluedroid host, PB-GATT or GATT Proxy bearer. Negative signed callback return is interpreted as an unsigned length. NimBLE adapter is not affected. | High 7.1; affected v5.2.7, v5.3.5, v5.4.4, v5.5.5, v6.0.2. | Extended esp32-ble-malformed-packet-hardening. v5.2.8, v5.3.6, v5.5.6 and v6.0.3 are fixed; v5.4.5 pending; v6.1+ not affected. |
| GHSA-c26h-gm53-qg83: https://github.com/espressif/esp-idf/security/advisories/GHSA-c26h-gm53-qg83 | OpenThread Border Router ND6 parser; requires CONFIG_OPENTHREAD_BORDER_ROUTER=y and a crafted ICMPv6 Router Advertisement on the infrastructure link. Thread end devices and non-BR builds are outside scope. | High 7.1; affected v5.2.7, v5.3.5, v5.4.4, v5.5.4, v6.0.2. | Added to security-advisory triage. Fixed v5.2.8, v5.3.6, v5.5.5 and v6.0.3; v5.4.5 pending; v6.1+ not affected. No runtime workaround; restrict infrastructure-link reachability until patched. |
| ESP-IDF #19415: https://github.com/espressif/esp-idf/issues/19415 | ESP32-C3, ESP-IDF v5.5.5, NimBLE central, BLE 1M; intermittent ATT timeout and multi-second notification delivery gaps. | Opened 2026-11-11; issue report has no raw controller capture and is not a maintainer-confirmed regression. | Existing BLE throughput, connection-budget and notification-backpressure skills cover the investigation class. No new skill added; require HCI/VHCI trace and independent reproduction. |

### Release and ecosystem snapshot

- ESP-IDF releases visible on 2026-11-11: v5.5.6 (2026-10-16), v6.0.3 (2026-09-02), v6.1 (2026-08-27), v5.3.6 (2026-09-15), v5.2.8 (2026-09-11). v5.2 reached EOL in August 2026.
- Arduino-ESP32 latest stable visible: 3.3.12, based on ESP-IDF v5.5.5 (2026-09-18). 4.0.0-RC1 is a pre-release based on ESP-IDF v6.1 (2026-09-23). The base IDF version is a risk indicator only; verify the actual bundled component and configuration before declaring a product exposed.
- PlatformIO platform-espressif32 v8.0.0 was published 2026-10-19. Issue #1792 about a DFRobot FireBeetle 2 flash-size/partition confusion was closed 2026-11-06. Pin the platform and inspect the resolved framework package; do not assume PlatformIO's platform tag equals an ESP-IDF release tag.
- Arduino-ESP32 #13096 remains open and awaiting triage (ESP32-S3 HWCDC disconnect on latest master, Windows 11 + WSL2); #13102 is an open USB CDC feature request, not a confirmed defect.
- No recent Stack Overflow or Reddit discussion located in this scan independently confirms the exact upstream advisory or issue mechanisms. User discussions are not used as a substitute for Espressif's advisory or issue evidence.

No Google search-volume or popularity ranking is claimed. Affected-version ranges are advisory-specific; do not merge them into one generic "ESP-IDF vulnerable" range.

## Weekly follow-up research: 2026-12-02

### Advisory and release baseline

- **Espressif AR2026-009** is an official Bug Advisory dated 2026-11-20, not a new security-category advisory. It applies to ESP32-P4 only and covers stale L1 cache data during early startup. Fix commits: 10047e3 (master), 1e74088 (release/v6.1, fixed in v6.1.1), ae974f8 (release/v6.0, v6.0.4 pending), f761a64 (release/v5.5, v5.5.7 pending), edaa313 (release/v5.4, v5.4.5) and db32f7d (release/v5.3, v5.3.7 pending). High-risk conditions include skipped bootloader image validation, all L2MEM image segments shorter than 64 KB, and the first Secure Boot public-key digest procedure. Do not conflate this startup issue with runtime CPU/DMA cache coherency in #19496.
- ESP-IDF **v5.4.5** was published 2026-11-27. Its release notes include the P4 stale-L1-cache fix, a Classic Bluetooth ACL-throughput fix after role switch, protected broadcast management-frame replay-counter handling, and security fixes in HTTP server, HTTPS OTA, Protocomm and Wi-Fi. ESP-IDF v6.1.1 already contains the AR2026-009 fix; v6.0.4, v5.5.7 and v5.3.7 were still listed as pending in the advisory on 2026-12-02.
- Arduino-ESP32 **4.0.0** was released 2026-11-18 on ESP-IDF v6.1.1. Do not mix v4.0.0 reports with the v3.3.x line.
- PlatformIO platform-espressif32 **8.0.0** remains the latest release found; its release notes list Arduino 3.3.12 and ESP-IDF 6.1, not Arduino 4.0.0. Pin and inspect the resolved framework package rather than inferring it from the platform tag.

### New or materially updated upstream reports

| Source | Target and version | Symptom / conditions | Evidence and action |
|---|---|---|---|
| [AR2026-009](https://documentation.espressif.com/ar2026-009_bug_advisory_concerning_esp32-p4_applications_reading_stale_data_in_l1_cache_at_startup_en.pdf) | ESP32-P4 only; affected IDF commits are listed above | Stale L1 cache may be read during early startup; stalls, wrong PMU parameters, MMU assertions and non-deterministic resets. Risk depends on bootloader validation, image segment sizes and Secure Boot provisioning path. | Official Espressif advisory. Upgrade bootloader or application to the listed fixed commit; application OTA is sufficient when bootloader cannot be changed. |
| [ESP-IDF #19532](https://github.com/espressif/esp-idf/issues/19532) | ESP32-S2FNR2 rev1.0; IDF release/v6.1 commit 1c8a2feb, Wi-Fi lib d2c5909; espressif/wifi_aware 0.1.0 | NAN availability time bitmaps may be merged across channels, scheduling slots where the peer is off-channel; retries may continue beyond the common resource block. | Detailed reporter monitor-mode and per-slot measurements; local same-channel filter improved one iPhone test, but no upstream fix. Intersect time and channel availability and bound retries to the CRB. |
| [ESP-IDF #19519](https://github.com/espressif/esp-idf/issues/19519) | ESP32-S3, IDF v6.1.1, NimBLE CoC, encrypted macOS central on PSM 0x0080 | A 47-byte SDU can return BLE_HS_ENOMEM; the reported implementation frees the SDU and returns the same status for zero progress and partial transmission, disconnecting after a positive offset. | In progress upstream. Preserve an application-owned copy; do not blindly retry an ambiguous SDU. Size MSYS pools for maximum SDU and concurrency; reporter measured 354 notifications/300 s after pool sizing. |
| [ESP-IDF #19514](https://github.com/espressif/esp-idf/issues/19514) | ESP32-D0WDR2-V3 rev3.1 / WROOM-32E-N8; IDF v6.1.0 commit fff9895c82d744c7237be8847347bdd1b07c6643 | With ft_enabled=1 and WPA2-PSK 802.11r, fast reassociation to the same AP can leave DHCP OFFER visible at the radio but not delivered to lwIP; DHCP retries then fall back to AutoIP 169.254.x.x. | Reporter captures support the radio-to-lwIP boundary; GTK reinstall is a hypothesis. ft_enabled=0 is a reporter workaround that sacrifices FT, not a general fix. |
| [ESP-IDF #19510](https://github.com/espressif/esp-idf/issues/19510) | Ethernet static IPv4; reported on v6.1 after v5.3.1 | With CONFIG_LWIP_DHCP_DOES_ARP_CHECK=y, the initial GARP may be suppressed while static IP setup does not start ACD; first ping can be delayed until periodic GARP. | Source-path analysis is detailed, but packet capture and timing confirmation remain pending. Do not disable DHCP ARP checking as a blanket workaround. |
| [ESP-IDF #19509](https://github.com/espressif/esp-idf/issues/19509) | ESP32-S31 preview, IDF v6.1, Linux cdc_acm | After EN reset the CDC IN endpoint enumerates but sends no data; reporter reads serial_in_ep_data_free=0 while endpoint is idle. Host bus reset does not recover it. | Reporter says a wr_done=1 register write restored 5/5 EN-reset runs. This is not an upstream fix; do not copy raw register writes into production. |
| [ESP-IDF #19529](https://github.com/espressif/esp-idf/issues/19529) | ESP32-S31 preview, IDF v6.1/v6.1.1 and release/v6.1 | BR/EDR eSCO setup asserts or fails to complete with HCI audio path/WBS; page/inquiry scan also asserts on the reported controller library revisions. | Single detailed report with 5/10 eSCO assertions on v6.1 and repeated scan failures on v6.1.1; no confirmed fix. Keep S31 preview scope explicit. |
| [ESP-IDF #19533](https://github.com/espressif/esp-idf/issues/19533) | ESP32-S31 rev0.0, IDF v6.1/v6.1.1, BT library revisions from 2026-11-25/29 | A remote Classic HID device paging the S31 triggers acl lmp unpack failed, err:260, opcode:47; link completes but authentication/L2CAP never starts, then disconnects with reason 0x13. | Detailed HCI comparison against an Android host; the unanswered LMP timing-accuracy request is a hypothesis. No maintainer fix yet. |
| [ESP-IDF #19535](https://github.com/espressif/esp-idf/issues/19535) | Windows, ESP-IDF v6.1-dev commit 338f3411101 | CONFIG_IDF_INIT_VERSION in sdkconfig.defaults is not imported when generating a new sdkconfig, weakening reproducible configuration workflows. | Build-system report, not a hardware defect; awaiting resolution. |
| [Arduino #13189](https://github.com/espressif/arduino-esp32/issues/13189) | Adafruit Feather ESP32-C6, Arduino-ESP32 v4.0.0 | RMT write from a FreeRTOS timer callback never returns; ordinary task/setup calls work. | Reporter suspects timer-daemon self-deadlock because the callback blocks waiting for event-group work deferred to the same timer task. Keep callbacks non-blocking and defer RMT work to a worker task. |
| [Arduino #13190](https://github.com/espressif/arduino-esp32/issues/13190) | Waveshare ESP32-C6 Zero, Arduino-ESP32 v4.0.0 | Zigbee setPowerSource() reports failure in the On/Off Light example. | Open report; call ordering and endpoint registration need maintainer diagnosis. Do not assume all Zigbee power-source attributes are broken. |
| [Arduino #13186](https://github.com/espressif/arduino-esp32/issues/13186) | ESP32-WROOM-32E / D0WD-Q5 rev3.01; Arduino v3.3.x line and latest master | Reporter says BLE bond CCCD restore and NVS initialization behavior changed. | No reproduction steps supplied; needs triage. Do not infer a confirmed regression from the report alone. |

### Skill and test changes in this update

- Added esp32-nimble-l2cap-coc-ownership for CoC SDU ownership, partial-send ambiguity, MSYS pool sizing and safe retry semantics.
- Extended esp32-security-advisory-version-triage, esp32-software-timer-load-audit, esp32-wifi-roaming, esp32-ethernet-link-recovery, esp32-usb-serial-jtag-debug and esp32-wifi-coexistence-scheduling.
- Added semantic tests for the advisory's chip/version matrix, timer-daemon blocking, 802.11r/DHCP diagnosis, static GARP, S31 USB reset behavior, NAN slot scheduling and NimBLE CoC ownership. The harness installer count assertion now derives from the skill tree.

### Domain coverage and evidence limits

- **Wi-Fi:** 802.11r same-AP reassociation/DHCP and Wi-Fi Aware NAN scheduling.
- **BLE / Classic BT:** NimBLE CoC ownership ambiguity; S31 BR/EDR preview-controller reports; Arduino bond/CCCD report needs reproduction.
- **FreeRTOS / RMT:** timer-daemon callback can block the completion path.
- **Ethernet:** initial GARP behavior under DHCP ARP-check Kconfig.
- **USB:** S31 USB-Serial-JTAG IN endpoint after EN reset.
- **Memory/cache/security:** official P4 stale-L1-cache bug advisory and its fixed commit matrix.
- **Modbus/RS485/LoRa, ADC/GPIO, power/Brownout, Flash/NVS/OTA and TLS/MQTT:** no new high-confidence issue from the selected primary sources in this window.

A targeted Reddit/Stack Overflow cross-check did not provide an independent current reproduction of these exact reports. Issue-author source analysis, maintainer confirmation, merged fixes and released fixes remain distinct evidence levels. No search-volume or popularity claims are made. All board-level, RF, cache, DMA and reset behavior still requires the exact target and hardware.




## Weekly follow-up research: additional issue triage — 2026-12-02

This follow-up extends the initial December scan with newly opened ESP-IDF reports from 2026-11-30 to 2026-12-02. They remain tied to their reported source revision and hardware; no maintainer confirmation is implied.

| Source | Target and version | Symptom / conditions | Evidence boundary and action |
|---|---|---|---|
| [ESP-IDF #19542](https://github.com/espressif/esp-idf/issues/19542) | ESP32 ECO3 rev3.1; reporter used IDF v5.5.5 and says the same path exists in release/v5.5, v6.0, v6.1 and master | `BOOTLOADER_SKIP_VALIDATE_IN_DEEP_SLEEP` + `BOOTLOADER_APP_ANTI_ROLLBACK`, eFuse secure_version=1 and app secure_version=1: fast-load skips the app descriptor, compares metadata version 0, then rejects after app IRAM has overwritten bootloader IRAM; fallback can IllegalInstruction and RTCWDT reset. | Detailed source trace and one-board reproduction; local patch only, no upstream fix. Existing anti-rollback skill now forbids shipping this option pair until fixed and hardware-qualified. Use full validation; never burn eFuses on a production unit. |
| [ESP-IDF #19543](https://github.com/espressif/esp-idf/issues/19543) | ESP-IDF master at c5e7775; SoC/board/release branch not specified | Security 2 stores a 12-byte nonce in a byte array and casts it to an AES-GCM IV type containing a 32-bit counter; member alignment is not guaranteed by the size assertion. | Source-review report only; no hardware reproduction or maintainer response. Added an alignment invariant to security/provisioning guidance; verify both Xtensa and RISC-V builds without changing wire encoding. |
| [ESP-IDF #19541](https://github.com/espressif/esp-idf/issues/19541) | ESP32-D0WD-V3 rev3.1, Bluedroid A2DP source, Wi-Fi STA; IDF v5.5.5, release/v5.5 and master | SBC frame debt is assigned to UINT8 before threshold clamp; after >256 owed frames (reporter estimates ~743 ms at 44.1 kHz/128-sample frames) the debt wraps and audio falls behind. | Reporter supplies source trace and a local UINT32 intermediate patch, but no upstream fix. Added boundary/stall guidance; confirm exact return type and controller behavior before patching. |
| [ESP-IDF #19540](https://github.com/espressif/esp-idf/issues/19540) | ESP32-S3; ESP-IDF v6.1/v6.1.1 uses nimble-1.6.0-idf; master/release/v6.2 uses nimble-1.10.0-idf | Identity-address peer has BLE_ADDR_ANY as its RPA sentinel; wildcard lookup can overwrite another peer's RPA record and NVS persistence logs rc=28. | Maintainer reply 2026-12-02 corrects the reporter's version tuple: master/v6.2 already skip the RPA write; v6.1 still needs the supplied patch. The identity-address wrapper is not durable: it consumes a BLE_STORE_MAX_BONDS slot and can trigger eviction of another bonded peer at capacity. Validate full bond-table behavior.
| [ESP-IDF #19528](https://github.com/espressif/esp-idf/issues/19528) | ESP-IDF v6.1.0, Ethernet DHCP client, CONFIG_LWIP_DHCP_DOES_ARP_CHECK=y | If etharp_query() fails during ACD, the reported path may return before incrementing probes or scheduling the 500 ms timeout, leaving DHCP_STATE_CHECKING. | Source analysis is detailed, but field device logs do not prove this caused the observed missing IP event. Test injected ARP errors; do not disable duplicate-address checking blindly. |
| [ESP-IDF #19539](https://github.com/espressif/esp-idf/issues/19539) | ESP32-C6; IDF 5.5.5 → 6.1.1, Arduino 3.3.12 → 4.0.0, PlatformIO 55.03.312 → 61.04.00, toolchain 14.2 → 15.2 | Reporter measures +81,296 bytes flash code and 3,601 bytes over a 1,310,720-byte app partition; map deltas include libtfpsacrypto.a +133,380 and libmbedcrypto.a -91,804. | Multiple build layers changed together, so no isolated root cause. Use map/symbol diffs and one-variable-at-a-time A/B builds; preserve OTA slot/rollback constraints. |
| [ESP-IDF #19538](https://github.com/espressif/esp-idf/issues/19538) | ESP32-P4 + C6 DevBoard, IDF v6.1.1; reporter says same code works on v5.5.5 | After a 2-second timer deep-sleep wake, esp_reset_reason() returns ESP_RST_DEEPSLEEP but esp_sleep_get_wakeup_cause() reports ESP_SLEEP_WAKEUP_BT despite no radio use. | No debug logs or diagnostic archive supplied; needs triage and target reproduction. The sleep skill now requires both reset reason and wake cause to be recorded. |
| [ESP-IDF #19546](https://github.com/espressif/esp-idf/issues/19546) | Classic ESP32, reports cite IDF v5.1.2/v5.5.1 | User requests a way to disable or tune SA Query after disconnects. | This is a configuration request, not proof of a defect. Do not disable PMF/SA Query as a blanket workaround; collect reason codes, AP model, MFP settings and retry timing. |

### Release and advisory correction

- ESP-IDF **v5.4.5 was published 2026-11-27**. Its official release notes include the ESP32-P4 stale-L1-cache fix (AR2026-009 commit edaa313), HTTPS OTA rejecting plain HTTP unless explicitly enabled, multiple Protocomm fixes, BLE/NimBLE and Bluedroid bounds fixes, a DHCP-server OOB-read fix, and Wi-Fi protected-management-frame replay-counter handling. The BIP replay-counter byte-order change means older ESP firmware may drop deauthentication/disassociation frames after 256 frames per IGTK; update both ends of an ESP-to-ESP link. The release also disables ECDSA Secure Boot V2 on ESP32-H2; treat that as a target-specific provisioning change, not a generic setting.
- AR2026-009 is an official **bug advisory**, not a new security-category advisory. It applies to ESP32-P4 only. v6.1.1 and v5.4.5 contain listed fixes; as of this scan v6.0.4, v5.5.7 and v5.3.7 were still pending in the advisory matrix.
- Arduino-ESP32 **4.0.0** was released 2026-11-18 on ESP-IDF v6.1.1. PlatformIO platform-espressif32 **8.0.0** release notes list Arduino 3.3.12 and ESP-IDF 6.1, so do not assume PlatformIO 8.0.0 resolves Arduino 4.0.0.
- PlatformIO #1797 reports slow Windows builds on a Ryzen 9 9950X3D while Linux on the same machine is faster; it is an open environment-specific report, not evidence of an ESP32 firmware runtime defect.

No new high-confidence report in this sweep justified a separate skill for ADC/GPIO, Brownout/power, SPI/I2C, Modbus/RS485 or LoRa. No Google search-volume or popularity claim is made.


## Weekly follow-up research: storage, power, ISR and network edge cases — 2026-12-02

| Source | Target and version | Symptom / conditions | Evidence boundary and action |
|---|---|---|---|
| [ESP-IDF #19524](https://github.com/espressif/esp-idf/issues/19524) | ESP32-P4 v3.2, IDF v6.1.1; same component code reported in v5.5.x | Failed multi-block CMD25 can return ESP_OK if ACMD22 succeeds, hiding a missing final sector; a separate failed path may omit CMD12 and leave the card busy. | Open source-level report with 2/35,787 mismatches in one 15-minute run. Preserve the write error, issue CMD12 and verify card-ready state; exact card/host HIL required. |
| [ESP-IDF #19522](https://github.com/espressif/esp-idf/issues/19522) | ESP32-P4NRW32X v3.2, IDF v6.1.1, CONFIG_ESP_VBAT_INIT_AUTO=y | Main 3.3 V rail removed during VBAT deep sleep; about 2.4 mA drawn from supercap and unpowered rail held at 0.9-1.0 V on two custom boards. | Reporter register measurements, no Espressif root-cause response. Do not use PMU modes 0/3 as a blanket fix; they do not supply the LP domain. Requires board-level rail measurement. |
| [ESP-IDF #19520](https://github.com/espressif/esp-idf/issues/19520) | ESP32-S3 Thread BR, IDF v6.1.1; esp-thread-lib release/v6.1 and master | Prefix hooks compare prefix_length >> 3 whole bytes; /60 route behaves as /56 and can select a wrong next hop. | Static disassembly only, no over-the-air reproduction; not a memory-safety issue. Validate partial-byte masks and route selection on a BR/RCP setup. |
| [ESP-IDF #19503](https://github.com/espressif/esp-idf/issues/19503) | ESP32-S3, IDF v5.5.6/v6.0.3/v6.1.1/master, TWAI ISR cache-safe config | TX-done ISR can reach flash through xEventGroupClearBits and a compiler-split queue helper during flash writes. | Reporter bench comment: 2/2 unpatched runs reset; local IRAM patch completed 5,000 flash writes without reset. Open issue; not an upstream merged fix. |
| [ESP-IDF #19516](https://github.com/espressif/esp-idf/issues/19516) | ESP32 rev3.1/QEMU, master and release/v5.5 | A live session with lru_counter=0 is skipped by httpd_sess_close although trigger_close returns ESP_OK; post-TLS idle clients retain a socket and TLS buffers. | Open source-path report. LRU-bump workaround interacts with stale queued-close issue #19103; prefer generation-safe session identity. |
| [ESP-IDF #19508](https://github.com/espressif/esp-idf/issues/19508) | ESP32-S31 preview, IDF v6.1-dev commit 7b9cc1ac, SMP/tickless idle/PSRAM/Wi-Fi/USB | esp_restart() intermittently freezes with peripherals still powered; reporter also finds RTC WDT does not count during automatic light sleep. | One-board rate report and no minimal reproducer; needs Espressif triage. Do not disable watchdogs or generalize preview-chip behavior. |
| [ESP-IDF #19547](https://github.com/espressif/esp-idf/issues/19547) | ESP-IDF master, internal Wi-Fi TX API | Requests documentation of esp_wifi_internal_tx() buffer constness/lifetime and ownership contract. | Documentation request, not a demonstrated runtime defect. Avoid depending on the internal API in production without a supported lifetime contract. |
| [Arduino #13200](https://github.com/espressif/arduino-esp32/issues/13200) | ESP32-C6, Arduino 3.3.12 → 4.0.0; same IDF/toolchain/PlatformIO migration tuple as #19539 | Independently reports the same +81,296-byte flash growth and +3,601-byte partition overflow, with the same crypto-library map deltas. | Corroborates the size symptom, not the root cause: SDK, Arduino, PlatformIO and toolchain all changed together. |
| [Arduino #13181](https://github.com/espressif/arduino-esp32/issues/13181) | ESP32-S3 rev0.2, Arduino-ESP32 4.0.0 | touchRead() returned zero because SOC_TOUCH_SENSOR_NUM was removed and the GPIO helper compiled the no-touch stub. | Issue closed 2026-11-26 after reporter supplied a patch tested on one S3 board; do not assume other targets are hardware-qualified. |
| [ESP-IDF #19494](https://github.com/espressif/esp-idf/issues/19494) | ESP32-P4, IDF v6.0.1 | Hardware AES-GCM initialization failure leaked DMA allocations. | Issue closed 2026-11-27 after a maintainer supplied a cleanup patch; verify the exact merged/backported release before treating older branches as fixed. |

### Ecosystem and security status

- ESP-IDF v5.4.5 was published 2026-11-27. Its official release notes include Protocomm, HTTP server, HTTPS OTA, BLE/NimBLE, Bluedroid and DHCP-server security fixes; it also disables ECDSA Secure Boot V2 on ESP32-H2 and changes the BIP replay-counter byte order. Update both ESP peers to avoid old firmware dropping protected deauthentication/disassociation frames after 256 frames per IGTK.
- No new security-category GHSA dated 2026-11-25 through 2026-12-02 was found. The latest ESP-IDF GitHub advisories in the scanned list were GHSA-rjvf-fxv5-x87j (2026-11-02, BLE Mesh GATT stack overflow), GHSA-49x8-xqjg-2pjg (2026-10-27, ESP-TEE stack-pointer boundary) and GHSA-c26h-gm53-qg83 (2026-10-30, Thread Border Router ND6 OOB write). AR2026-009 (2026-11-20) is a bug advisory for ESP32-P4 stale L1 cache, not a new security advisory.
- Arduino-ESP32 4.0.0 remains a separate IDF v6.1.1-based line from 3.3.x. PlatformIO platform-espressif32 8.0.0 release notes list Arduino 3.3.12 and IDF 6.1; verify the actual resolved framework package.
- PlatformIO #1797 remains an open Windows/CPU-specific slow-compile report; it is not an ESP32 firmware runtime issue.

No new high-confidence report in this scan justified a separate skill for ADC/GPIO, Brownout outside the P4 VBAT case, Modbus/RS485 or LoRa. No search-volume or popularity claim is made.


## Follow-up research: December 9, 2026 runtime, cache, display and network issues

Research date: 2026-12-09. Delta checked against the prior 2026-12-02 issue wave. New issue reports remain evidence for their exact target/version tuple, not proof of a universal defect.

| Source | Reported target / version | Symptom and reproducibility | Evidence status / action |
|---|---|---|---|
| ESP-IDF [#19580](https://github.com/espressif/esp-idf/issues/19580) | ESP32-P4 rev v3.2, dual-core 400 MHz; IDF v5.5.5 and current master code inspection | Concurrent peer-core stores during C2M cache writeback/cache suspension; reporter describes lost dirty stores under multi-hour SDMMC/TinyUSB/AES-SHA GDMA and flash/NVS stress. | Detailed source-path report, open and not maintainer-confirmed. Extend DMA/cache ownership review; require peer-core synchronization across the whole cache-maintenance interval. |
| ESP-IDF [#19579](https://github.com/espressif/esp-idf/issues/19579) | ESP32-P4 rev v3.2, 360–400 MHz; IDF v5.5.5 and current master code inspection | XTAL GPTimer raw-counter set can race with immediate APB reload-register restore before 40 MHz timer-domain latch. | Open report; proposed synchronization is not an upstream fix. Extend timer audit; test exact clock source, reload mode and silicon. |
| ESP-IDF [#19573](https://github.com/espressif/esp-idf/issues/19573) | ESP32-S3 rev v0.1, IDF v6.1, 8-bit i80 ILI9488 panel | GDMA LLI ring fails after about 75 nodes with `lli full start=0 need=2 avail=0`; descriptor 0 remains DMA-owned. | Reproducer details are strong, but root cause is reporter inference. Extend DMA descriptor ownership coverage; do not attribute to PSRAM or heap exhaustion. |
| ESP-IDF [#19597](https://github.com/espressif/esp-idf/issues/19597) | ESP32-P4 rev v3.2, Arduino-ESP32 4.0.0 / IDF v6.1.1, GUITION JC1060P470C_I_W_Y | Repeated DSI external-memory underrun logs and flickering/blue output reported with encryption enabled. | New report with videos/config but no isolated cause. Extend RGB/DSI bandwidth investigation; encryption is a correlation, not yet root cause. |
| ESP-IDF [#19595](https://github.com/espressif/esp-idf/issues/19595) | IDF v6.1.1 commit 051e4c4eb20, release/v6.1; Linux TAP host target | DHCP option 26 MTU may be applied from an unaccepted offer or a reply later rejected by lwIP; two-server reproducer lowers MTU to 576. | Detailed target-independent lwIP report. Extend DHCP diagnostics; verify packet capture and accepted lease identity. |
| ESP-IDF [#19569](https://github.com/espressif/esp-idf/issues/19569) | ESP32-S31 rev v0.0 (report also names ESP32-H4 BTDM port); release/v6.2 commit 528030656a8 and master c5e77756710 | Cross-core NimBLE/BTDM event-queue remove/get race can assert on Core 1 while host drains on Core 0; reporter provides a minimal reproducer and hardware run. | Strong reporter evidence, open/unmerged. Pin NimBLE API callers to the host core as temporary containment; audit queue and event metadata synchronization in task/ISR paths. |
| ESP-IDF [#19568](https://github.com/espressif/esp-idf/issues/19568) | ESP32-S3, IDF v6.1 | Async I2C master transfer reportedly lost when bus idle; issue points to transaction start/binding order in i2c_master.c. | Sparse report with no complete reproducer in the issue body; needs investigation, no skill change. |
| ESP-IDF [#19565](https://github.com/espressif/esp-idf/issues/19565) | Target/version not sufficiently established in the surfaced report | Failed flash read reportedly mapped to ESP_ERR_NVS_NOT_FOUND and can lead to erasing intact NVS data. | High data-integrity concern but details require direct source/reproducer review. Mark needs investigation; do not change erase/recovery policy from title alone. |
| Arduino-ESP32 [#13220](https://github.com/espressif/arduino-esp32/issues/13220) | Arduino core 3.3.7 and 4.0.0; third-party BLE libraries | BLE controller memory release depends on including the matching marker header; libraries may compile but fail at runtime after the header rename/removal. | Open, assigned and linked to PR #13226. Update only after checking PR/release outcome; do not assume a core-wide fix. |
| Arduino-ESP32 [#13215](https://github.com/espressif/arduino-esp32/issues/13215) | ESP32-C6 Zigbee end device; Arduino 4.x reported | System timer reportedly steps backwards and triggers interrupt WDT in systimer_hal_get_counter_value. | Open report blocked upstream by ESP-IDF; exact core/IDF tuple and reproducer need review. |
| Arduino-ESP32 [#13229](https://github.com/espressif/arduino-esp32/issues/13229) | ESP32-S3, core version needs confirmation | malloc/tlsf_malloc crash reported. | Awaiting triage; insufficient detail for a root-cause claim or skill update. |

### Ecosystem and advisory delta

- ESP-IDF v6.2-beta1 was published 2026-12-08. It is a pre-release minor update based on v6.1 and is described as mostly compatible with v6.1 applications. Do not treat it as a production fix without checking the exact component/chip change and validating on target: https://github.com/espressif/esp-idf/releases/tag/v6.2-beta1
- Espressif's advisory index lists AR2026-009 (2026-11-20), a P4 stale-L1-cache startup bug advisory, distinct from the runtime concurrent-core cache-writeback report #19580: https://www.espressif.com/en/support/documents/advisories
- Arduino-ESP32 newest surfaced reports include #13220, #13218 and #13215. The BLE memory-header issue links to PR #13226; Zigbee OTA duplicate block handling is marked blocked upstream. Verify exact release notes before prescribing an update: https://github.com/espressif/arduino-esp32/issues
- PlatformIO platform-espressif32 v9.0.0 was released 2026-11-30. Its release notes add Arduino-ESP32 4.0.0 (IDF v6.1.1), ESP-IDF v6.1.1, and initial C5/H2 support. This is the current relevant PlatformIO baseline for reproducing Arduino 4.0.0 issues; pin the platform package rather than assuming an older 8.x framework tuple: https://github.com/platformio/platform-espressif32/releases/tag/v9.0.0
- No new security-category advisory dated 2026-12-02 through 2026-12-09 was confirmed in this scan. This is a bounded scan result, not a claim that no changes exist anywhere.

No separate skill was added: the new cache/DMA, GPTimer, DSI and DHCP evidence fits existing skills. The NVS, I2C and timer-backwards reports remain watchlist items pending fuller reproducer and maintainer triage. No search-volume or popularity claim is made.
