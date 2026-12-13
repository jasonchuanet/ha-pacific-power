"""Focused regression tests for the Pacific Power HTTP client."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = (
    REPOSITORY_ROOT / "custom_components" / "pacific_power" / "pacific_power.py"
)
SPEC = importlib.util.spec_from_file_location("pacific_power_api", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
pacific_power_api = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = pacific_power_api
SPEC.loader.exec_module(pacific_power_api)

PacificPowerUtility = pacific_power_api.PacificPowerUtility


class PacificPowerUtilityTest(unittest.TestCase):
    """Verify the provider-specific API contract and date parsing."""

    def test_provider_contract(self) -> None:
        """Use the Pacific Power hosts, policy, subsidiary, and timezone."""
        self.assertEqual(
            PacificPowerUtility.BASE_URL, "https://csapps.pacificpower.net"
        )
        self.assertEqual(
            PacificPowerUtility.AUTHORIZE_URL,
            "https://csapps.pacificpower.net/oauth2/authorization/" "B2C_1A_PAC_SIGNIN",
        )
        self.assertEqual(
            PacificPowerUtility.B2C_BASE_URL,
            "https://login.csapps.pacificpower.net",
        )
        self.assertEqual(PacificPowerUtility.SUBSIDIARY, "PacificPower")
        self.assertEqual(PacificPowerUtility.TZ, "America/Los_Angeles")

    def test_login_uses_pacific_power_subsidiary(self) -> None:
        """Send the exact Pacific Power account-list discriminator."""
        utility = PacificPowerUtility()

        def fake_request(method, url, data=None, headers=None):
            del method, data, headers
            if "SelfAsserted" in url:
                return b'{"status": "200"}'
            return b""

        def fake_encrypted_post(path, payload):
            if path == "/api/user/me":
                self.assertIsNone(payload)
                return {"id": "user-1", "webUserId": "web-user-1"}
            if path == "/api/self-service/getAccountList":
                self.assertEqual(
                    payload,
                    {
                        "getAccountListRequestBody": {
                            "request": {"webUserID": "web-user-1"},
                            "domain": {"pacifiCorpSubsidiary": "PacificPower"},
                        }
                    },
                )
                return {
                    "getAccountListResponseBody": {
                        "accountList": {
                            "webAccount": [{"accountNumber": "test-account"}]
                        }
                    }
                }
            self.fail(f"Unexpected encrypted endpoint: {path}")

        with (
            patch.object(utility, "_request", side_effect=fake_request),
            patch.object(utility, "_handshake"),
            patch.object(
                utility,
                "_parse_b2c_settings",
                return_value={
                    "hosts": {"tenant": "/tenant", "policy": "policy"},
                    "transId": "transaction",
                    "csrf": "csrf-token",
                },
            ),
            patch.object(utility, "_encrypted_post", side_effect=fake_encrypted_post),
            patch.object(utility, "_load_agreement"),
        ):
            utility.login("user@example.com", "password")

        self.assertEqual(utility.account["accountNumber"], "test-account")

    def test_currency_parser_is_locale_independent(self) -> None:
        """Parse formatted dollar values without changing global locale."""
        self.assertEqual(pacific_power_api._parse_currency("$1,234.56"), 1234.56)
        self.assertEqual(pacific_power_api._parse_currency("$0.00"), 0.0)
        self.assertEqual(pacific_power_api._parse_currency(0), 0.0)
        self.assertIsNone(pacific_power_api._parse_currency(None))
        self.assertIsNone(pacific_power_api._parse_currency(""))
        self.assertIsNone(pacific_power_api._parse_currency("not-a-number"))

    def test_24_hour_interval_rolls_into_next_day(self) -> None:
        """Interpret the provider's 24:00 value as next-day midnight."""
        parsed = pacific_power_api._parse_interval_end(
            "2026-07-31", "24:00", PacificPowerUtility.TZ
        )
        self.assertEqual(
            parsed,
            datetime(2026, 8, 1, 0, 0, tzinfo=ZoneInfo("America/Los_Angeles")),
        )

    def test_hourly_usage_uses_pacific_timezone(self) -> None:
        """Return correctly bounded Pacific-time hourly reads."""
        utility = PacificPowerUtility()
        utility.agreement = {
            "siteIDN": "site-1",
            "serviceSequence": "service-1",
            "registerType": "KWH",
        }
        response = {
            "getIntervalUsageForDateResponseBody": {
                "response": {
                    "intervalDataResponse": [
                        {
                            "readDate": "2026-07-31",
                            "readTime": "24:00",
                            "usage": "1.25",
                        }
                    ]
                }
            }
        }

        with patch.object(utility, "_encrypted_post", return_value=response):
            reads = utility.get_usage_by_hour(days=1)

        timezone = ZoneInfo("America/Los_Angeles")
        self.assertEqual(len(reads), 1)
        self.assertEqual(
            reads[0]["startTime"], datetime(2026, 7, 31, 23, 0, tzinfo=timezone)
        )
        self.assertEqual(
            reads[0]["endTime"],
            datetime(2026, 8, 1, 0, 0, tzinfo=timezone) - timedelta(seconds=1),
        )
        self.assertEqual(reads[0]["usage"], 1.25)

    def test_hourly_usage_handles_spring_dst_transition(self) -> None:
        """Subtract elapsed time in UTC across the Pacific spring-forward gap."""
        utility = PacificPowerUtility()
        utility.agreement = {
            "siteIDN": "site-1",
            "serviceSequence": "service-1",
            "registerType": "KWH",
        }
        response = {
            "getIntervalUsageForDateResponseBody": {
                "response": {
                    "intervalDataResponse": [
                        {
                            "readDate": "2026-03-08",
                            "readTime": "03:00",
                            "usage": "1.0",
                        }
                    ]
                }
            }
        }

        with patch.object(utility, "_encrypted_post", return_value=response):
            reads = utility.get_usage_by_hour(days=1)

        timezone = ZoneInfo("America/Los_Angeles")
        self.assertEqual(
            reads[0]["startTime"],
            datetime(2026, 3, 8, 1, 0, tzinfo=timezone),
        )
        self.assertEqual(
            reads[0]["endTime"],
            datetime(2026, 3, 8, 1, 59, 59, tzinfo=timezone),
        )
        self.assertEqual(
            reads[0]["endTime"].timestamp() - reads[0]["startTime"].timestamp(),
            3599,
        )


class RepositoryIdentityTest(unittest.TestCase):
    """Verify the installable integration identity."""

    def test_manifest_and_paths_use_pacific_power_domain(self) -> None:
        """Ship only the Pacific Power component and brand asset."""
        manifest_path = (
            REPOSITORY_ROOT / "custom_components" / "pacific_power" / "manifest.json"
        )
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest["domain"], "pacific_power")
        self.assertEqual(manifest["name"], "Pacific Power")
        hacs = json.loads((REPOSITORY_ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(hacs["homeassistant"], "2025.4.0")
        self.assertTrue((REPOSITORY_ROOT / "pacific-power-logo.svg").is_file())
        self.assertTrue(
            (
                REPOSITORY_ROOT
                / "custom_components"
                / "pacific_power"
                / "brand"
                / "icon.png"
            ).is_file()
        )
        self.assertFalse(
            (REPOSITORY_ROOT / "custom_components" / "rocky_mountain_power").exists()
        )
        self.assertFalse((REPOSITORY_ROOT / "rmp.png").exists())


if __name__ == "__main__":
    unittest.main()
