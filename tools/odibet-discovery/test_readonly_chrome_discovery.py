import unittest

from readonly_chrome_discovery import (
    classify,
    sanitize_promo_text,
    state_hints,
    validate_cdp_endpoint,
)


class DiscoveryHelpersTest(unittest.TestCase):
    def test_conservative_category_candidates(self):
        self.assertEqual(classify("Rain dropped - claim now"), "rain_candidate")
        self.assertEqual(classify("Ticket Rain is available"), "rain_candidate")
        self.assertEqual(classify("You've got a Free Bet!"), "free_bet_candidate")
        self.assertEqual(classify("Free bets available"), "free_bet_candidate")
        self.assertEqual(classify("Rain dropped; Free Bet available"), "ambiguous_rain_and_free_bet")
        self.assertEqual(classify("I like rain on weekends"), "ordinary_chat_or_other")
        self.assertEqual(classify("Free bets are fun"), "ordinary_chat_or_other")
        self.assertEqual(classify("Your claim has expired"), "claim_or_promotion_status_candidate")
        self.assertEqual(classify("Good morning"), "ordinary_chat_or_other")

    def test_sanitizer_keeps_promo_suffix_and_redacts_handle(self):
        result = sanitize_promo_text("Player Name: Rain dropped for @private_user")
        self.assertEqual(result, "Rain dropped for [redacted-handle]")
        self.assertNotIn("Player Name", result)

    def test_state_hints_require_visible_evidence(self):
        hints = state_hints("Free Bet expired", [{"label": "Claim", "disabled": True}])
        self.assertIn("expired_text_visible", hints)
        self.assertIn("claim_control_visible_not_clicked", hints)
        self.assertIn("claim_control_disabled", hints)
        self.assertEqual(state_hints("Rain offer", []), [])

    def test_cdp_endpoint_is_loopback_only(self):
        for endpoint in (
            "http://127.0.0.1:9222",
            "http://localhost:9222",
            "http://[::1]:9222/",
        ):
            self.assertEqual(validate_cdp_endpoint(endpoint), endpoint)
        for endpoint in (
            "https://127.0.0.1:9222",
            "http://192.168.1.20:9222",
            "http://example.com:9222",
            "http://user@127.0.0.1:9222",
            "http://127.0.0.1:9222/json?token=secret",
            "http://127.0.0.1:99999",
            "not-a-url",
        ):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                validate_cdp_endpoint(endpoint)


if __name__ == "__main__":
    unittest.main()
