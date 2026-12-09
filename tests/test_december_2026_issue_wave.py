"""Semantic regression tests for the 2026-12-02 ESP32 issue wave."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"


def skill(name):
    return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")


class December2026IssueWaveTests(unittest.TestCase):
    def test_p4_advisory_has_exact_scope_and_fixed_commit_matrix(self):
        text = skill("esp32-psram-cache-access-review")
        for token in (
            "AR2026-009", "2026-11-20", "ESP32-P4",
            "BOOTLOADER_SKIP_VALIDATE_ALWAYS", "64 KB",
            "10047e3", "1e74088", "ae974f8", "f761a64",
            "edaa313", "db32f7d", "v6.1.1", "v5.4.5",
        ):
            self.assertIn(token, text)
        self.assertIn("not the same mechanism", text.lower())
        self.assertIn("application ota update is sufficient", text.lower())

    def test_timer_callback_does_not_block_the_timer_daemon(self):
        text = skill("esp32-software-timer-load-audit")
        for token in (
            "#13189", "Arduino-ESP32", "ESP32-C6",
            "xEventGroupSetBitsFromISR", "xEventGroupWaitBits",
            "timer service task", "RMT_WAIT_FOR_EVER", "worker task",
        ):
            self.assertIn(token, text)
        self.assertIn("must not perform a blocking", text.lower())

    def test_ft_dhcp_failure_separates_observation_from_gtk_hypothesis(self):
        text = skill("esp32-wifi-roaming")
        for token in (
            "#19514", "ESP32-D0WDR2-V3", "v6.1.0",
            "ft_enabled", "DHCPOFFER", "dhcp_recv()",
            "169.254.x.x", "AutoIP", "GTK",
        ):
            self.assertIn(token, text)
        self.assertIn("remains a hypothesis", text.lower())
        self.assertIn("sacrifices 802.11r", text)

    def test_static_garp_review_does_not_disable_dhcp_arp_check_blindly(self):
        text = skill("esp32-ethernet-link-recovery")
        for token in (
            "#19510", "CONFIG_LWIP_DHCP_DOES_ARP_CHECK",
            "CONFIG_LWIP_ESP_GRATUITOUS_ARP",
            "CONFIG_LWIP_GARP_TMR_INTERVAL",
            "esp_netif_set_ip_info()", "gratuitous arp",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("do not disable dhcp arp checking", text.lower())
        self.assertIn("packet capture", text.lower())

    def test_s31_usb_register_write_is_not_promoted_to_a_product_fix(self):
        text = skill("esp32-usb-serial-jtag-debug")
        for token in (
            "#19509", "ESP32-S31", "serial_in_ep_data_free",
            "wr_done", "EN reset", "host-side USB bus reset",
        ):
            self.assertIn(token, text)
        self.assertIn("not an Espressif-confirmed fix", text)
        self.assertIn("do not hard-code", text.lower())

    def test_nan_scheduler_requires_same_channel_and_common_window(self):
        text = skill("esp32-wifi-coexistence-scheduling")
        for token in (
            "#19532", "ESP32-S2FNR2", "wifi_aware",
            "same primary channel", "common resource block",
            "off-channel", "monitor-mode captures",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("not an upstream fix", text.lower())

    def test_l2cap_coc_ambiguous_enomem_cannot_trigger_blind_retry(self):
        text = skill("esp32-nimble-l2cap-coc-ownership")
        for token in (
            "#19519", "ESP32-S3", "v6.1.1",
            "BLE_HS_ENOMEM", "TX_UNSTALLED", "47-byte",
            "partial", "MSYS", "PSM 0x0080",
        ):
            self.assertIn(token, text)
        self.assertIn("do not blindly retry", text.lower())
        self.assertIn("application-owned copy", text.lower())
        self.assertIn("offset", text.lower())

    def test_research_log_preserves_primary_issue_links_and_limits(self):
        text = (ROOT / "docs" / "research" / "field-issue-patterns.md").read_text(
            encoding="utf-8"
        )
        for token in (
            "2026-12-02", "AR2026-009", "#19532", "#19519",
            "#19514", "#19510", "#19509", "#19529", "#19533",
            "#19535", "#19542", "#19543", "#19541", "#19540",
            "#19539", "#19538", "#19528", "#19546",
            "#19524", "#19522", "#19520", "#19503", "#19516",
            "#19508", "#19547", "#13200", "#13181", "#19494",
            "nimble-1.6.0-idf", "release/v6.2", "BLE_STORE_MAX_BONDS",
            "#13189", "#13190", "#13186", "needs triage", "No search-volume",
        ):
            self.assertIn(token, text)


    def test_deep_sleep_fast_boot_is_not_combined_with_anti_rollback(self):
        text = skill("esp32-anti-rollback-policy")
        for token in (
            "#19542", "ESP32 ECO3 rev3.1", "v5.5.5",
            "CONFIG_BOOTLOADER_SKIP_VALIDATE_IN_DEEP_SLEEP",
            "CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK",
            "SECURE_VERSION=1", "secure_version=1",
            "IllegalInstruction", "RTCWDT",
        ):
            self.assertIn(token, text)
        self.assertIn("do not ship this kconfig combination", text.lower())
        self.assertIn("not an upstream fix", text.lower())

    def test_security2_nonce_storage_requires_alignment_not_only_size(self):
        text = skill("esp32-security-and-provisioning")
        for token in (
            "#19543", "c5e7775", "uint8_t", "aes_gcm_iv_t",
            "32-bit counter", "12-byte", "alignment",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("no maintainer response", text.lower())
        self.assertIn("wire representation", text.lower())

    def test_nimble_identity_address_rpa_fix_is_version_scoped_and_capacity_safe(self):
        text = skill("esp32-ble-bond-lifecycle")
        for token in (
            "#19540", "nimble-1.6.0-idf", "nimble-1.10.0-idf",
            "ESP-IDF v6.1", "release/v6.2", "BLE_ADDR_ANY",
            "BLE_STORE_MAX_BONDS", "rc=28", "identity-address",
            "RPA record", "unpair",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("maintainer correction", text.lower())
        self.assertIn("not a durable fix", text.lower())
        self.assertIn("10-bond test stayed below", text.lower())

    def test_a2dp_frame_debt_uses_wide_intermediate_before_clamp(self):
        text = skill("esp32-audio-buffer-underrun")
        for token in (
            "#19541", "ESP32-D0WD-V3", "v5.5.5",
            "UINT8", "UINT32", "256", "743 ms",
            "frm_nb_threshold", "44.1 kHz",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("not yet an upstream fix", text.lower())

    def test_dhcp_arp_probe_error_has_bounded_state_recovery(self):
        text = skill("esp32-lwip-network-diagnostics")
        for token in (
            "#19528", "v6.1.0", "CONFIG_LWIP_DHCP_DOES_ARP_CHECK",
            "etharp_query()", "DHCP_STATE_CHECKING", "500 ms",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("do not disable arp checking", text.lower())
        self.assertIn("device logs do not yet prove", text.lower())

    def test_c6_size_migration_requires_one_variable_at_a_time(self):
        text = skill("esp32-binary-size-regression")
        for token in (
            "#19539", "ESP32-C6", "v5.5.5", "v6.1.1",
            "81,296", "3,601", "libtfpsacrypto.a",
            "libmbedcrypto.a", "toolchain",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("not an isolated", text.lower())
        self.assertIn("ota partitions", text.lower())

    def test_p4_timer_wakeup_cause_report_remains_unconfirmed(self):
        text = skill("deep-sleep-timer-wakeup-reliability")
        for token in (
            "#19538", "ESP32-P4", "C6 DevBoard", "v6.1.1",
            "ESP_RST_DEEPSLEEP", "ESP_SLEEP_WAKEUP_BT",
            "no debug logs",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("needs triage", text.lower())
        self.assertIn("reset reason", text.lower())


    def test_twai_cache_safe_path_is_transitively_iram_safe(self):
        text = skill("esp32-flash-cache-disabled-path")
        for token in (
            "#19503", "ESP32-S3", "v6.1.1",
            "CONFIG_TWAI_ISR_CACHE_SAFE", "CONFIG_TWAI_IO_FUNC_IN_IRAM",
            "xEventGroupClearBits", "twai_frame_queue_push$part$0",
            "IRAM_ATTR", "5,000 flash writes",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("not an upstream merged fix", text.lower())
        self.assertIn("2/2 runs", text.lower())

    def test_sdmmc_failed_cmd25_preserves_error_and_stops_card(self):
        text = skill("esp32-sdmmc-card-lifecycle")
        for token in (
            "#19524", "ESP32-P4 v3.2", "v6.1.1", "v5.5.x",
            "CMD25", "ACMD22", "ESP_OK", "CMD12",
            "32-sector", "last sector",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("preserve the original cmd25 error", text.lower())
        self.assertIn("no upstream fix", text.lower())

    def test_p4_vbat_backfeed_is_not_hidden_by_disabling_lp_domain(self):
        text = skill("esp32-deep-sleep-current-audit")
        for token in (
            "#19522", "ESP32-P4NRW32X v3.2", "v6.1.1",
            "CONFIG_ESP_VBAT_INIT_AUTO", "VDD_BAT",
            "2.4 mA", "0.9-1.0 V",
            "PMU_LP_SLEEP_VDDBAT_MODE", "0/3", "LP domain",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("not a confirmed universal", text.lower())
        self.assertIn("two custom boards", text.lower())

    def test_ipv6_route_prefix_matching_checks_partial_octet_bits(self):
        text = skill("esp32-ipv6-readiness-review")
        for token in (
            "#19520", "ESP32-S3", "v6.1.1",
            "prefix_length >> 3", "/60", "/56",
            "16 times wider", "remaining bits in the last byte", "mask",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("not an over-the-air reproduction", text.lower())
        self.assertIn("not a memory-safety", text.lower())

    def test_http_server_close_validates_session_generation_not_only_lru(self):
        text = skill("esp32-http-server")
        for token in (
            "#19516", "lru_counter == 0", "httpd_sess_trigger_close()",
            "ESP_OK", "max_open_sockets=1", "lru_purge_enable=false",
            "httpd_sess_update_lru_counter()", "#19103",
            "generation", "40 KB",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("do not apply the lru bump blindly", text.lower())
        self.assertIn("still-live socket", text.lower())


    def test_s31_nimble_btdm_event_queue_race_keeps_core_affinity_workaround_scoped(self):
        text = skill("esp32-cross-core-data-ownership")
        for token in (
            "#19569", "ESP32-S31", "v0.0", "528030656a8",
            "c5e77756710", "wr_btdm_osal_eventq_remove",
            "Core 0", "Core 1", "2,835,288",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("not an upstream merged fix", text.lower())
        self.assertIn("pin all tasks", text.lower())

    def test_p4_cache_writeback_requires_peer_core_quiescence_and_is_unconfirmed(self):
        text = skill("esp32-dma-cache-psram")
        for token in (
            "#19580", "ESP32-P4", "v3.2", "v5.5.5",
            "ESP_CACHE_MSYNC_FLAG_DIR_C2M", "peer core",
            "SDMMC", "TinyUSB", "AES/SHA GDMA",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("not a maintainer-confirmed", text.lower())
        self.assertIn("do not assume a local critical section", text.lower())

    def test_i80_gdma_ring_wrap_checks_descriptor_reclaim_not_heap_only(self):
        text = skill("esp32-dma-cache-psram")
        for token in (
            "#19573", "ESP32-S3", "v0.1", "v6.1",
            "max_transfer_bytes=307200", "lli full start=0 need=2 avail=0",
            "DMA-owned", "PSRAM", "internal SRAM",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("descriptor", text.lower())
        self.assertIn("heap-exhaustion cause", text.lower())

    def test_p4_gptimer_race_preserves_clock_domain_and_version_scope(self):
        text = skill("esp32-software-timer-load-audit")
        for token in (
            "#19579", "ESP32-P4", "v3.2", "v5.5.5",
            "GPTimer", "reload_count=0", "40 MHz",
            "APB", "XTAL",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("open clock-domain hypothesis", text.lower())
        self.assertIn("do not insert arbitrary fixed delays", text.lower())

    def test_p4_dsi_underrun_does_not_assume_encryption_is_root_cause(self):
        text = skill("esp32-rgb-panel-bounce-buffer-recovery")
        for token in (
            "#19597", "ESP32-P4", "v3.2", "Arduino-ESP32 4.0.0",
            "v6.1.1", "JC1060P470C_I_W_Y",
            "can't fetch data from external memory fast enough",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("encryption is not isolated", text.lower())
        self.assertIn("do not disable flash encryption", text.lower())

    def test_dhcp_option_26_only_applies_from_accepted_ack(self):
        text = skill("esp32-lwip-network-diagnostics")
        for token in (
            "#19595", "v6.1.1", "051e4c4eb20",
            "DHCPOFFER", "ACK", "option 26", "MTU",
            "576", "two DHCP servers", "Linux target",
        ):
            self.assertIn(token.lower(), text.lower())
        self.assertIn("do not hardcode mtu 1500", text.lower())
        self.assertIn("no merged fix", text.lower())

    def test_december_nvs_and_i2c_reports_remain_watchlist_not_confirmed_fixes(self):
        text = (ROOT / "docs" / "research" / "field-issue-patterns.md").read_text(
            encoding="utf-8"
        )
        for token in (
            "#19565", "needs investigation", "#19568", "#19569",
            "sparse report", "#13220", "#13226",
            "#13215", "#13229", "v6.2-beta1", "v9.0.0", "AR2026-009",
        ):
            self.assertIn(token.lower(), text.lower())


if __name__ == "__main__":
    unittest.main()
