---
name: esp32-lwip-network-diagnostics
description: Use when an ESP32 connects to Wi-Fi or Ethernet but DNS, DHCP, TCP sockets or long-running network sessions fail; especially when reconnects leak resources or packet loss appears only under load.
license: MIT
---

# lwIP and network lifecycle diagnostics

A connected Wi-Fi station is not proof that the IP layer or application socket is healthy.
Diagnose link, address configuration, DNS, route, TCP and application protocol as separate layers.

## Capture the environment

- Record SoC, ESP-IDF or Arduino core version, lwIP configuration and Wi-Fi/Ethernet driver.
- Record AP/router model, DHCP lease behavior, DNS server, VLAN and IPv4/IPv6 assumptions.
- Capture timestamps for link-up, DHCP completion, DNS lookup, connect, TLS handshake and first payload.
- Distinguish a Wi-Fi association event from an IP-ready event.
- Avoid assuming that a private LAN uses one fixed gateway or DNS address.

## DHCP and address lifecycle

- Treat DHCP lease acquisition, renewal and address loss as explicit state transitions.
- Clear stale application connections when the local address changes.
- Do not start cloud clients before the network stack reports a usable IP configuration.
- For static addresses, validate subnet, gateway and DNS independently; an IP address alone does not provide a route.
- Log the assigned address, netmask, gateway and DNS servers without exposing credentials.
- Test router restart, lease renewal, AP roam and Ethernet cable removal.

## DNS diagnosis

- Separate hostname resolution failures from TCP connect timeouts.
- Record the queried hostname, resolver result and elapsed time; do not log secrets embedded in URLs.
- Test multiple DNS servers only as a controlled diagnostic, not as an unexplained hardcoded fallback.
- Respect DNS TTL and avoid caching an address forever.
- Validate IPv4/IPv6 assumptions and the address family returned by the resolver.
- A successful ping to an IP does not prove DNS works.

## Socket lifecycle and resource bounds

- Give every socket a single clear owner and close it on every success and error path.
- Bound connect, send and receive timeouts; a blocking socket must not monopolize a control task.
- Handle partial sends and receives; TCP is a byte stream, not a message protocol.
- Define reconnect backoff with jitter to avoid synchronized reconnect storms.
- Limit concurrent sockets and queued payload bytes; report backpressure instead of allocating indefinitely.
- Distinguish application heap loss from TCP states such as TIME_WAIT and from driver-owned buffers.

## Observability

- Track counts for DNS failures, connect failures, resets, timeouts, bytes and active sockets.
- Log state transitions, not every packet; high-volume logs can change timing and hide the fault.
- Capture lwIP statistics only when the relevant build configuration enables them.
- Use packet capture at the AP/router or Ethernet switch to separate device behavior from network behavior.
- Redact tokens, passwords, session cookies and private payloads before sharing traces.

## Verification

1. Test DNS success, NXDOMAIN, timeout and resolver loss.
2. Restart the AP/router while requests are active.
3. Drop the Ethernet link or force Wi-Fi roam during a TCP transfer.
4. Send payloads larger than one TCP segment and verify framing handles partial reads.
5. Run a long-duration reconnect soak and track heap, largest free block and socket count.
6. Verify backoff remains bounded and the control loop continues to meet its deadline.

## Acceptance criteria

- Host tests cover TCP stream reassembly, retry backoff and connection-state transitions.
- Hardware tests name the AP/router, DHCP/DNS setup, framework version and test duration.
- Resource graphs distinguish free heap, largest block and socket lifecycle.
- No issue is called a memory leak until socket and TCP-state evidence is checked.

## References

- ESP-IDF lwIP: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-guides/lwip.html
- ESP-IDF Wi-Fi: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-guides/wifi.html
- lwIP documentation: https://www.nongnu.org/lwip/2_1_x/


## DHCP client can remain in CHECKING after an ARP probe error — ESP-IDF #19528 (2026-11-30)

Open report scope: ESP-IDF v6.1.0, Ethernet DHCP client, `CONFIG_LWIP_DHCP_DOES_ARP_CHECK=y`. If `etharp_query()` returns an error during either ACD probe, the reported `send_probe_once()` path returns before incrementing the probe count or scheduling the 500 ms timeout; `DHCP_STATE_CHECKING` can therefore persist without another transition. The reporter traced the source path and saw missing `IP_EVENT_ETH_GOT_IP` in one field application, but device logs do not yet prove that this path caused the field event.

Capture DHCP/ACD state and ARP return codes; fault-inject `etharp_query()` errors and verify a bounded retry/timeout reaches a defined terminal state. Do not disable ARP checking as a blanket workaround because it changes duplicate-address detection.

Reference: https://github.com/espressif/esp-idf/issues/19528


## DHCP option 26 can mutate MTU from an unaccepted offer — ESP-IDF #19595 (2026-12-07)

An open report against ESP-IDF v6.1.1 (commit `051e4c4eb20`), release/v6.1 and a code inspection of master describes target-independent lwIP behavior on the Linux TAP host target. Extra DHCP options are reportedly applied from an unselected DHCPOFFER or a DHCP reply that lwIP later rejects. In the two-server reproducer, server B's unaccepted offer lowers MTU to 576 even though the client accepts server A's lease. A malformed ACK can also alter MTU before being dropped. The report notes that the current path only lowers MTU, so a later lease without option 26 may not restore it.

**Symptoms:** unexpected IPv4 fragmentation, reduced TCP MSS, and possible datagram loss when fragmentation is disabled. The reporter provides a two-server test and a malformed-ACK test; the issue is not evidence that every ESP32 board or DHCP server is affected.

**Diagnosis:** capture DHCP DISCOVER/OFFER/REQUEST/ACK with server identifiers and option 26; log interface MTU before/after each state transition; reproduce with two DHCP servers and with a malformed ACK on the Linux target before testing the embedded target. Keep the DHCP state and accepted server identity in the trace.

Do not hardcode MTU 1500 or disable DHCP parsing as a blanket workaround. Verify driver MTU, peer network and fragmentation requirements. The proposed hook changes are under discussion; no merged fix is asserted.

Reference: https://github.com/espressif/esp-idf/issues/19595
