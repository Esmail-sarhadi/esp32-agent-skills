---
name: esp32-wifi-roaming
description: Use when designing Wi-Fi roaming, multi-AP failover, reconnect policy, RSSI thresholds or field deployments across access points.
license: MIT
---

# Wifi Roaming

Wi-Fi roaming behavior depends on station firmware, AP configuration, security mode, RF environment and framework version. A fixed RSSI threshold is not a universal roaming solution.

## Deployment survey

Record AP model/firmware, band, channel plan, security mode, RSSI and noise floor at each handoff area. Check overlapping coverage and channel utilization. Validate antenna placement inside the final enclosure; bench RSSI does not predict installed performance.

## Roaming policy

Define when to scan, disconnect and avoid ping-pong between APs. Use hysteresis and minimum dwell time; a single weak sample should not trigger a roam. Prefer AP-assisted 802.11k/v/r only when both infrastructure and station support are confirmed. Do not assume seamless fast transition on every ESP32 target.

## Reconnect state machine

Separate association, authentication, DHCP and application-server availability. Use bounded exponential backoff with jitter and reset backoff after stable operation. Preserve local control during outage and avoid blocking event callbacks. Do not restart the entire device for every AP loss.

## Validation

| Scenario | Measure |
|---|---|
| Walk between AP cells | Handoff interruption and packet loss |
| Same SSID, different security | Association result |
| AP disappears | Recovery time and retry load |
| RSSI fluctuates near threshold | Ping-pong count |
| DHCP server delayed | State and timeout behavior |
| Busy 2.4 GHz channel | Latency and loss under load |

## Agent rules

Do not promise seamless roaming without target/AP evidence. Log BSSID, channel, RSSI, disconnect reason, DHCP state and outage duration. Keep application reconnect independent from Wi-Fi association.

## Field evidence to capture

- Record the exact ESP32 SoC, module, board revision and schematic revision.
- Record framework, compiler, driver version and relevant configuration flags.
- Preserve raw measurements and error codes before applying filters or retries.
- Separate a suspected cause from a reproduced root cause and a verified fix.
- Link the test result to a reproducible fixture or documented manual procedure.

## Version and safety boundary

Check the selected target's datasheet, errata and framework release notes before choosing APIs or pin capabilities. Electrical protection, isolation, overcurrent limits and safe outputs must be designed independently of firmware. A passing host test is not evidence of electrical compliance or field reliability.

## 802.11r fast reassociation can strand DHCP after a same-AP reconnect — ESP-IDF #19514 (2026-11-27)

The open report is scoped to **ESP32-D0WDR2-V3 revision 3.1**, an ESP32-WROOM-32E-N8 custom board, **ESP-IDF v6.1.0** commit **fff9895c82d744c7237be8847347bdd1b07c6643**, and a WPA2-PSK AP with 802.11r enabled.

With **wifi_sta_config_t.ft_enabled = 1**, a quick disconnect/reconnect to the **same AP** can leave DHCP DISCOVER retransmitting until AutoIP selects **169.254.x.x**. The reporter's external capture sees the AP's broadcast DHCPOFFER, and the device's promiscuous capture sees the protected frame at the radio with GTK Key ID 1, but lwIP never logs **dhcp_recv()**. This separates the observed failure from an ordinary AP DHCP outage: the frame reaches the MAC/radio path but is not delivered to the DHCP client.

The reporter suspects that the fast-transition path fails to reinstall or reuse the group key correctly. That remains a hypothesis, not a confirmed root cause.

### Workaround and diagnostic boundary

Setting **ft_enabled = 0** removed the failure in the reporter's repeated tests, but sacrifices 802.11r fast roaming. Treat it as a diagnostic workaround for this exact configuration, not a universal fix. Increasing **CONFIG_LWIP_AUTOIP_TRIES** only delays the link-local fallback. The report also says that adding a delay before the application's reconnect call did not solve it.

Capture BSSID, association/reassociation frames, FT information elements, GTK/key-install events where observable, DHCP DISCOVER/OFFER, the device promiscuous callback and lwIP DHCP state logs. Compare fast reassociation to the same AP, a full association after a longer disassociation, and a roam to a different AP. Keep 802.11k/v settings and AP firmware recorded.

Reference: https://github.com/espressif/esp-idf/issues/19514 and the ESP-IDF 802.11r configuration guide: https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/wifi-driver/security-and-roaming.html

