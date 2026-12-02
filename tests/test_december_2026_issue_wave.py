"""Semantic regression tests for the 2026-12-02 ESP32 issue wave."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"


def skill(name):
    return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")


class December2026IssueWaveTests(unittest.TestCase):
    def test_p4_advisory_has_exact_scope_and_fixed_commit_matrix(self):
        text = skill("esp32-security-advisory-version-triage")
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
            "#19535", "#13189", "#13190", "#13186",
            "needs triage", "No search-volume",
        ):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main()
