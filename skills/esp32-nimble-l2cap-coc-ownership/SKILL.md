---
name: esp32-nimble-l2cap-coc-ownership
description: Use when sending NimBLE LE Credit Based Connection (L2CAP CoC) SDUs where allocation failures, partial transmission, ownership and retry semantics must be distinguished.
license: MIT
version: "1.0.0"
---

# NimBLE L2CAP CoC SDU Ownership

## Purpose and decision boundary

Use this skill for the NimBLE host's LE Credit Based Connection (L2CAP CoC) send path. It is not a guide to ATT notifications, GATT writes or Classic Bluetooth L2CAP. The key engineering question is whether an SDU was not sent at all, was partially submitted, or reached a terminal completion state when an allocation error occurs.

Freeze the exact SoC, silicon revision, ESP-IDF release/commit, NimBLE host revision, peer OS/controller, PSM, encryption state, MTU/MPS, maximum SDU length, MSYS pool configuration, ACL buffer counts, concurrent channels and send context. Treat missing values as unknown.

## Required inputs

- Exact target, module/board and ESP-IDF version or commit.
- NimBLE host configuration, MSYS1/MSYS2 block counts and sizes, ACL RX/TX buffer counts and low-water marks.
- L2CAP PSM, negotiated MTU/MPS, credit policy, maximum application SDU and concurrent channel count.
- Peer implementation and OS version; encrypted or unencrypted link.
- Whether send is called from a task, callback or event handler.
- Application copy/ownership policy, retry policy and channel-disconnect handling.
- Logs for ble_l2cap_send(), BLE_L2CAP_EVENT_COC_TX_UNSTALLED, channel events, pool usage and HCI/L2CAP traffic.

## Ownership and progress model

Treat the SDU as a stateful transfer, not as one atomic function call. Distinguish:

1. **Application-owned source copy:** the durable bytes the application can safely use to recover or report a failed send.
2. **NimBLE transmit SDU/buffer:** ownership may transfer to the host according to the pinned API and error path.
3. **Fragment progress:** whether any part of the SDU has already been submitted to the controller/peer.
4. **Terminal channel state:** successful completion, an explicit failure, or channel teardown.

ESP-IDF issue #19519 reports an ESP32-S3 / ESP-IDF v6.1.1 NimBLE L2CAP CoC case where a 47-byte SDU returns BLE_HS_ENOMEM with default MSYS pools. The issue author traced ble_l2cap_coc_continue_tx() freeing the SDU and clearing the transmit slot on the ENOMEM path. If the transmit offset is already positive, the channel is also disconnected. The same error value is observed when no byte was submitted and when a prefix was already sent.

This report means the synchronous return code and asynchronous BLE_L2CAP_EVENT_COC_TX_UNSTALLED status may not tell the application whether retrying the same payload is safe. Confirm the exact source and ownership contract for the pinned NimBLE revision before relying on any assumed behavior.

## Invariants

- Keep an application-owned copy of every SDU until the application has observed an unambiguous terminal outcome.
- Never assume BLE_HS_ENOMEM means zero progress. Inspect the pinned source/API contract and channel events.
- Do not blindly retry an SDU after a partial prefix may have been transmitted; that can duplicate application data at the peer.
- Do not free the application's recovery copy merely because NimBLE accepted or freed its internal mbuf.
- Treat channel teardown after partial transmission as a new session. Reconcile sequence numbers or application framing before resuming.
- Size MSYS pools for the maximum SDU fragmentation, simultaneous channels and other host traffic; leave measured headroom rather than sizing only for the average packet.
- Do not use a free-block snapshot as a reservation. Other host activity can consume the pool between the check and the send.
- Bound retries and recovery. A persistent pool shortage must produce backpressure or a visible failure, not an unbounded retry loop.
- Preserve the exact status, SDU length, offset/progress evidence, pool low-water marks and channel state in diagnostics. Do not log peer secrets or device keys.

## Failure analysis

| Observation | Interpretation to test | Safe application response |
|---|---|---|
| BLE_HS_ENOMEM, no progress known | Allocation may have failed before the first fragment, but status alone may not prove it | Retain source copy; do not retry until the pinned implementation gives an unambiguous no-progress contract |
| BLE_HS_ENOMEM after positive transmit offset | A prefix may already have reached the peer; the channel may be disconnected | Do not resend the same SDU on the old channel; recover at the application framing/sequence layer |
| TX_UNSTALLED reports ENOMEM | Asynchronous queue recovery does not necessarily reveal fragment progress | Correlate with channel state and the exact NimBLE source path |
| Small SDUs pass, larger SDUs fail | MSYS/ACL pool capacity or fragmentation pressure may be insufficient | Measure pool low-water marks and size for worst-case SDU and concurrency |
| Failure appears only with encryption or multiple channels | Additional buffers or concurrent traffic may change the pool budget | Repeat with one variable changed; do not infer a cryptographic defect from ENOMEM alone |

## Validation plan

### Static and source-level

1. Inspect the exact ble_l2cap_send() contract in the pinned ESP-IDF/NimBLE revision.
2. Trace every ble_l2cap_coc_continue_tx() error path and identify when the SDU is freed, the offset is reset, the channel is disconnected and the TX_UNSTALLED event is emitted.
3. Record whether the caller retains ownership for every return value and whether the same behavior exists in later releases.
4. Review application code for reuse, freeing or resubmission of the source buffer before terminal completion.

### Host and integration

- Unit-test the application send state machine with allocation failure before progress, after a partial prefix, and during channel teardown.
- Test the exact maximum SDU, boundary lengths around MPS, and the reporter's 47-byte case.
- Exercise one and multiple channels, encrypted and unencrypted links, and competing BLE traffic.
- Verify that a retry cannot duplicate a previously submitted prefix.
- Record MSYS1/MSYS2 and ACL buffer low-water marks rather than only the configured pool sizes.

### Hardware-in-loop

The upstream report used ESP32-S3 / ESP-IDF v6.1.1 and a macOS CoreBluetooth central with an encrypted link on PSM 0x0080. The reported default pools were 12 MSYS1 blocks, 24 MSYS2 blocks and 24 ACL receive buffers; a 47-byte SDU reproduced ENOMEM while smaller exchanges succeeded. Pool sizing that allowed the maximum SDU to fit reportedly completed 354 notifications over 300 seconds without ENOMEM in that setup. These are reporter-specific measurements, not universal pool recommendations.

Repeat on the exact board and peer. Capture HCI/L2CAP events, SDU sequence numbers, channel close events and pool high-water/low-water data. A successful host unit test does not prove radio/controller delivery.

## Required outputs

- Exact target/framework/NimBLE tuple and peer details.
- Maximum SDU, MTU/MPS, credit and pool budget.
- Ownership table for every send return and asynchronous event.
- A state machine for no-progress, partial-progress, completion and channel teardown.
- Bounded retry/backpressure policy and application-level duplicate protection.
- Reproducer, raw logs, pool measurements and hardware-only validation gaps.

## Review checklist

- [ ] The application retains a recovery copy until terminal completion.
- [ ] The exact pinned NimBLE source has been inspected for SDU freeing and offset behavior.
- [ ] ENOMEM is not treated as proof that no bytes were sent.
- [ ] Partial progress cannot cause a duplicate resend.
- [ ] MSYS and ACL pools have measured headroom under maximum SDU and concurrency.
- [ ] Channel teardown and application resynchronization are tested.
- [ ] The peer, PSM, security state and exact firmware commit are recorded.

## References

- ESP-IDF issue #19519: https://github.com/espressif/esp-idf/issues/19519
- NimBLE CoC implementation in ESP-IDF v6.1.1: https://github.com/espressif/esp-idf/blob/v6.1.1/components/bt/host/nimble/nimble/host/src/ble_l2cap_coc.c
