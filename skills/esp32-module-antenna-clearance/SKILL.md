---
name: esp32-module-antenna-clearance
description: Use when designing, reviewing, debugging or validating module antenna clearance for ESP32 firmware; apply target-specific constraints, failure analysis and measurable verification before release.
license: MIT
version: "1.0.0"
---

# MODULE ANTENNA CLEARANCE

## Purpose and decision boundary

This skill treats **MODULE ANTENNA CLEARANCE** as a focused engineering activity in an ESP32 product: design review, layout planning and release verification. It is not a substitute for the module datasheet, the enclosure drawing or a measured range test.

Confirm the module variant and board revision, then invoke this skill when a change affects where the antenna sits, what surrounds it, or the production RF acceptance criteria. Do not invoke it merely because a project contains an ESP32.

## Required inputs

Collect the module variant and its antenna-area length from the module datasheet; board outline with the feed point; enclosure drawing with every metal, battery, display and foam part; stack-up showing copper under the antenna; layout distances to crystal, USB and UART; and the RF acceptance criterion (range or throughput). Mark any missing value **unknown**; never infer a module's antenna length from its family name.

## Engineering model

### Scope to inspect

An antenna that works on the eval board and loses most of its range inside a
product did not break; it was put next to metal, a battery or a screen. The
Espressif hardware design guidelines ("Positioning a Module on a Base Board")
state the rule with one number: at least 15 mm of clearance in all directions
inside the housing. Everything else is a shape rule: the on-board PCB antenna
should hang off the base board edge with its feed point at the edge; if it
cannot, cut the base board away on both sides of and below the antenna; and
never place the module in the board centre with a hollowed-out island. The
guidelines also ask for ground copper with dense vias near the antenna, and
for keeping crystals, USB and UART lines away from it, without giving a
distance for those.

The executable half of this skill is `tools/antenna_keepout.py`. Give it the
antenna length, the feed distance from the board edge, the housing clearance
and what sits inside the zone; it exits non-zero when clearance is under
15 mm or metal is inside the zone.

### Design procedure

1. **Freeze the module.** Confirm the exact module variant and the length of
   its antenna area from the module datasheet; the keep-out figure in the
   guidelines is drawn per module family.
2. **Place the antenna off the edge.** Feed point at the board edge, antenna
   extending past it. Record the overhang in mm.
3. **Cut the board if it cannot overhang.** Remove base-board material on
   both sides of and below the antenna; do not hollow out a centre island.
4. **Measure the housing clearance.** 15 mm minimum in all directions,
   measured to the nearest metal, battery, display or foam.
5. **Keep copper and vias near the feed.** Ground pour with dense vias next
   to the antenna; clear copper under the antenna area itself.
6. **Separate noise sources.** Crystal, USB, UART and switchers away from the
   antenna; the guidelines give no number, so record your chosen distance.
7. **Run the checker.** `python tools/antenna_keepout.py --module-antenna-mm 14 --feed-from-edge 0 --clearance 15 --ground-near`
   and treat a non-zero exit as a layout change.
8. **Verify on the final product.** Throughput and range test in the real
   enclosure, with the battery fitted; an eval-board RF result is not
   evidence.

## Constraints and invariants

- Freeze target identity; cross-check datasheet, technical reference manual, module datasheet and schematic; verify reset and boot waveforms.
- Treat reset, power loss, peripheral removal and communication loss as explicit states.
- Never assume a pin, peripheral, memory capability, clock source or feature is common across all ESP32 variants.
- Keep ISR work bounded; never perform blocking I/O, heap-heavy work or unbounded loops in interrupt context.
- Bound every queue, buffer, retry loop and timeout; define overflow and timeout actions.
- Preserve units and numeric ranges at interfaces. Validate untrusted values before allocation, indexing, arithmetic or hardware actuation.
- Do not disable brownout detection, watchdogs, authentication or integrity checks to hide a failure.
- Do not claim functional safety, electrical isolation, regulatory compliance or hardware validation without applicable evidence.

## Failure analysis

| Stimulus | Questions | Required evidence |
|---|---|---|
| Metal in the keep-out | Does a shield, screw, battery can or display sit within 15 mm of the antenna? | Enclosure drawing with the 15 mm zone marked; pass/fail |
| Antenna over board material | Does less than half the antenna hang past the board edge? | Board outline with feed point and overhang in mm |
| Copper under the antenna | Is any layer poured under the antenna area, or is the board cut away? | Stack-up and layout capture of the antenna area |
| Noise and housing | Are crystal, USB or UART routed next to the antenna; is the enclosure metal or metalised film? | Layout distances; material datasheet; RX sensitivity |
| Final assembly | Was the RF test run with the battery and cables fitted? | Range and throughput log on the production build |

## Verification plan

Create a verification record containing requirement ID; design element; test ID; method; stimulus; expected and actual result; target board and SoC/module revision; firmware commit; toolchain version; instrumentation; calibration status; environmental conditions; units; pass/fail result; raw log or capture; deviations; and unresolved risks.

Use host-side deterministic tests for pure logic, target-side tests for MCU/peripheral behavior, and system/HIL tests for board-level interactions. A successful compile proves only that a build completed; it does not prove electrical correctness or field reliability.

## Deliverables

1. Layout note with antenna overhang, feed distance and the 15 mm zone marked on the enclosure drawing.
2. `tools/antenna_keepout.py` output with the measured inputs.
3. Range and throughput log on the production build, battery fitted, in the real enclosure.
4. Open-risk list and the evidence still needed (simulation, material datasheet or test).

## Review checklist

- [ ] Target SoC, module, board and framework versions are explicit.
- [ ] Electrical and timing assumptions have sources or are labelled assumptions.
- [ ] Resource ownership and concurrency rules are documented.
- [ ] Startup, reset, brownout, disconnect and overload behavior are defined.
- [ ] Timeouts, retries, allocations and buffers are bounded.
- [ ] Invalid input and partial failure cannot cause unsafe actuation or memory corruption.
- [ ] Tests cover normal, boundary, negative and recovery behavior.
- [ ] Hardware claims are supported by measurements on the stated revision.
- [ ] Logs identify firmware commit, configuration and test setup.
- [ ] Remaining risks are visible; unverified results are never marked passed.

## References and source policy

Use official Espressif documentation for the exact target and framework:

- ESP-IDF Programming Guide: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/
- ESP-IDF API Reference: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/
- Espressif technical documents: https://www.espressif.com/en/support/documents/technical-documents
- ESP Hardware Design Guidelines, PCB Layout Design, "Positioning a Module on a Base Board" and "RF" (15 mm clearance, edge placement, board cut-out, ground vias near the feed): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c6/pcb-layout-design.html
- ESP-IDF releases: https://github.com/espressif/esp-idf/releases

For external components and protocols, prefer the manufacturer's datasheet and applicable protocol specification. Record document revision and access date. If an official source does not support a claim, state that limitation instead of inventing a register, pin capability or timing number.
