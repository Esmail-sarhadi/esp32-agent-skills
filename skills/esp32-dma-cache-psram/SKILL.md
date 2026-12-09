---
name: esp32-dma-cache-psram
description: Use when debugging DMA failures, PSRAM buffers, cache coherency, alignment, camera, SPI, I2S or peripheral transfer corruption.
license: MIT
---

# Dma Cache Psram

DMA-capable memory and external PSRAM are not interchangeable on every ESP32 target. Memory capability, alignment, cache state and peripheral restrictions vary by SoC and IDF release.

## Memory capabilities

Allocate buffers using documented capability flags for the selected target and driver. Check whether a peripheral can DMA directly to PSRAM or requires internal DMA-capable SRAM. Do not infer behavior from another ESP32 family or Arduino core version. Record alignment and transfer-size constraints.

## Cache coherency

For targets with cache-coherency or cache-maintenance requirements, follow the peripheral driver's documented synchronization path. Do not manually flush/invalidate cache unless the architecture and API require it. Ownership transitions must be explicit: CPU writes then DMA reads; DMA writes then CPU reads.

## Buffer lifecycle

Keep DMA buffers alive until completion callback/event. Do not return stack buffers or free memory while a transfer is in flight. Use ping-pong/double buffering for streaming and define backpressure when consumers are slower than producers. Avoid heap allocation in high-frequency callbacks.

## Diagnostics

Log allocation capability, address alignment, size, largest free block and DMA error code. Test minimum and maximum transfer sizes, with PSRAM enabled/disabled and under memory pressure. Compare internal-RAM baseline with PSRAM path to isolate capability problems.

## Agent rules

Never promise DMA from PSRAM without target/driver documentation. Do not use a pointer after transfer ownership ends. Include explicit lifetime, alignment and buffer-capacity contracts in examples.

## Field evidence to capture

- Record the exact ESP32 SoC, module, board revision and schematic revision.
- Record framework, compiler, driver version and relevant configuration flags.
- Preserve raw measurements and error codes before applying filters or retries.
- Separate a suspected cause from a reproduced root cause and a verified fix.
- Link the test result to a reproducible fixture or documented manual procedure.

## Version and safety boundary

Check the selected target's datasheet, errata and framework release notes before choosing APIs or pin capabilities. Electrical protection, isolation, overcurrent limits and safe outputs must be designed independently of firmware. A passing host test is not evidence of electrical compliance or field reliability.


## December 2026: descriptor-ring ownership and shared-cache synchronization

### ESP32-S3 i80 GDMA descriptor-ring wrap — ESP-IDF #19573 (2026-12-06)

An open report on ESP32-S3 rev v0.1 with ESP-IDF v6.1 and an 8-bit i80 ILI9488 panel describes a repeatable failure after a circular GDMA link list wraps. With `max_transfer_bytes=307200`, approximately 76 LLI nodes, 20 MHz pixel clock and queue depth 4, interleaving `esp_lcd_panel_io_tx_param()` window commands with 4096-byte `tx_color()` chunks eventually produces `lli full start=0 need=2 avail=0`. Descriptor 0 remains DMA-owned, and later color submissions fail. The reporter states that the same failure occurs with internal SRAM and PSRAM buffers and with more than 27 KB free internal DMA SRAM; therefore this report does not establish a PSRAM-capability or heap-exhaustion cause.

**Diagnostic procedure:** count descriptor allocation, completion and reclaim events; log ring head/tail and owner bits; reproduce past the wrap boundary; compare color-only transfers with interleaved command/color traffic. Do not reuse a descriptor or buffer merely because a callback fired unless the driver contract confirms ownership returned.

**Evidence limit:** this is one reporter's S3/v6.1 reproduction; no maintainer-confirmed root cause or released fix is recorded here. Do not generalize to SPI, RGB or DSI drivers.

Reference: https://github.com/espressif/esp-idf/issues/19573

### ESP32-P4 shared L1 DCache writeback concurrency — ESP-IDF #19580 (2026-12-07)

An open source-path report targets dual-core ESP32-P4 revision v3.2 at 400 MHz on ESP-IDF v5.5.5 and current master. The report focuses on concurrent peer-core stores to cached internal SRAM while `esp_cache_msync(..., ESP_CACHE_MSYNC_FLAG_DIR_C2M)` or cache suspension performs writeback. It identifies that a local spinlock/interrupt mask does not itself stop the peer core, and describes multi-hour stress involving SDMMC, TinyUSB, hardware AES/SHA GDMA and flash/NVS activity.

**Required invariants:** define which core can write each shared region during cache maintenance; prevent peer-core writes for the full documented maintenance interval using a supported synchronization mechanism; do not assume a local critical section serializes another CPU. Audit every cache-suspend/writeback path separately, including configurations with and without PSRAM.

**Do not copy an unreviewed patch or add ad-hoc CPU-stall code to production.** First reduce to a two-core shared-memory reproducer, preserve both cores' traces, and compare the exact silicon revision and IDF commit. The report is detailed but remains an open issue; its proposed root cause and stress setup are not a maintainer-confirmed silicon-wide defect.

Reference: https://github.com/espressif/esp-idf/issues/19580
