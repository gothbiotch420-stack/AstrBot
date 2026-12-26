"""Offline tests for the production read-only location check."""

import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import square_live_adapter as adapter


class LocationTest(unittest.TestCase):
    @patch.dict(os.environ, SQUARE_LIVE_LOCATION_ID="L", SQUARE_LIVE_MERCHANT_ID="M")
    @patch.object(adapter, "configured", return_value=True)
    @patch.object(adapter, "request")
    def test_bindings(self, request, configured):
        location = dict(id="L", merchant_id="M", currency="USD", status="ACTIVE",
                        capabilities=["CREDIT_CARD_PROCESSING"])
        request.return_value = {"location": location}
        self.assertEqual(adapter.check_location(), "active USD merchant matched")
        request.assert_called_once_with("/v2/locations/L")
        for key in location:
            request.return_value = {"location": {**location, key: None}}
            self.assertNotEqual(adapter.check_location(), "active USD merchant matched")
        configured.return_value = False
        request.reset_mock()
        self.assertEqual(adapter.check_location(), "unconfigured")
        request.assert_not_called()

    @patch.dict(os.environ, SQUARE_LIVE_ACCESS_TOKEN="fixture")
    @patch("urllib.request.urlopen", side_effect=HTTPError("private", 404, "private", {}, None))
    @patch("builtins.print")
    def test_error_redaction(self, log, network):
        with self.assertRaises(HTTPError):
            adapter.request("/v2/payments/private")
        log.assert_called_once_with("Square API", "GET", "payments", 404, flush=True)
