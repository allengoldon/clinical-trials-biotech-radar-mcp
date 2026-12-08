"""Offline unit tests for SSRF protection and SafeHttpFetcher retry/404/size guards."""

from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.fetcher import (
    FetchError,
    HttpNotFoundError,
    SSRFBlockedError,
    SafeHttpFetcher,
    _AllowlistedRedirectHandler,
    validate_public_https_url,
)


class _FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self._buf = io.BytesIO(payload)

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


class _FakeOpener:
    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.calls = 0

    def open(self, req: urllib.request.Request, timeout: float = 10.0) -> _FakeResponse:
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class TestFetcherSSRF(unittest.TestCase):
    def test_blocks_http_ip_credentials_ports_and_non_allowlisted_hosts(self) -> None:
        public_dns = lambda host, port: ["104.18.10.20"]

        for bad_url in (
            "",
            "http://clinicaltrials.gov/api/v2/studies",
            "https://user:pass@clinicaltrials.gov/api/v2/studies",
            "https://127.0.0.1/api/v2/studies",
            "https://169.254.169.254/latest/meta-data/",
            "https://2130706433/drug/drugsfda.json",
            "https://api.fda.gov:8443/drug/drugsfda.json",
            "https://evil.example.com/api/v2/studies",
            "https://clinicaltrials.gov/api/v2/studies\n",
        ):
            with self.assertRaises(SSRFBlockedError, msg=f"Should block: {bad_url!r}"):
                validate_public_https_url(bad_url, dns_resolver=public_dns)

    def test_blocks_private_loopback_cgnat_imds_and_v4_mapped_dns_results(self) -> None:
        url = "https://api.fda.gov/drug/drugsfda.json?limit=1"
        for private_ip in (
            "127.0.0.1",
            "10.0.0.5",
            "172.16.10.1",
            "192.168.1.100",
            "100.64.0.1",
            "169.254.169.254",
            "::1",
            "fc00::1",
            "fe80::1%eth0",
            "::ffff:127.0.0.1",
        ):
            with self.assertRaises(SSRFBlockedError, msg=f"Should block IP: {private_ip}"):
                validate_public_https_url(url, dns_resolver=lambda h, p, ip=private_ip: [ip])

    def test_allows_official_clinicaltrials_and_openfda_hosts_with_public_ip(self) -> None:
        public_dns = lambda host, port: ["23.45.67.89"]
        u1 = "https://clinicaltrials.gov/api/v2/studies?pageSize=5"
        u2 = "https://api.fda.gov/drug/drugsfda.json?limit=2"
        self.assertEqual(validate_public_https_url(u1, dns_resolver=public_dns), u1)
        self.assertEqual(validate_public_https_url(u2, dns_resolver=public_dns), u2)

    def test_redirect_handler_blocks_off_allowlist_redirect(self) -> None:
        handler = _AllowlistedRedirectHandler(
            allowed_hosts=frozenset({"clinicaltrials.gov", "api.fda.gov"}),
            dns_resolver=lambda h, p: ["23.45.67.89"],
        )
        req = urllib.request.Request("https://clinicaltrials.gov/api/v2/studies")
        with self.assertRaises(SSRFBlockedError):
            handler.redirect_request(
                req,
                io.BytesIO(b""),
                302,
                "Found",
                {},
                "https://169.254.169.254/latest/meta-data/",
            )

    def test_retries_429_raises_404_not_found_and_enforces_size_cap(self) -> None:
        sleeps = []
        http_429 = urllib.error.HTTPError(
            url="https://api.fda.gov/drug/drugsfda.json",
            code=429,
            msg="Too Many Requests",
            hdrs={"Retry-After": "1.2"},
            fp=io.BytesIO(b""),
        )
        opener = _FakeOpener(
            [
                http_429,
                _FakeResponse(json.dumps({"results": []}).encode("utf-8")),
            ]
        )
        fetcher = SafeHttpFetcher(
            max_retries=2,
            dns_resolver=lambda h, p: ["23.45.67.89"],
            sleep_fn=lambda s: sleeps.append(s),
            opener_factory=lambda: opener,
        )
        data = fetcher.get_json("https://api.fda.gov/drug/drugsfda.json")
        self.assertEqual(data["results"], [])
        self.assertEqual(opener.calls, 2)
        self.assertEqual(sleeps, [1.2])

        not_found_opener = _FakeOpener(
            [
                urllib.error.HTTPError(
                    url="https://api.fda.gov/drug/drugsfda.json",
                    code=404,
                    msg="Not Found",
                    hdrs={},
                    fp=io.BytesIO(b""),
                )
            ]
        )
        nf_fetcher = SafeHttpFetcher(
            max_retries=1,
            dns_resolver=lambda h, p: ["23.45.67.89"],
            opener_factory=lambda: not_found_opener,
        )
        with self.assertRaises(HttpNotFoundError):
            nf_fetcher.get_json("https://api.fda.gov/drug/drugsfda.json?search=unknown")

        oversized_opener = _FakeOpener([_FakeResponse(b"x" * 2048)])
        small_fetcher = SafeHttpFetcher(
            max_retries=0,
            max_response_bytes=1024,
            dns_resolver=lambda h, p: ["23.45.67.89"],
            opener_factory=lambda: oversized_opener,
        )
        with self.assertRaises(FetchError):
            small_fetcher.get_json("https://clinicaltrials.gov/api/v2/studies")


if __name__ == "__main__":
    unittest.main()
