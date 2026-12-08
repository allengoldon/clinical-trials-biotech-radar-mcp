"""Offline unit tests for MCP JSON-RPC server, CLI flags, glama.json, and .actor JSON schemas."""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.engine import RadarEngine
from src.main import run_cli
from src.mcp_server import ClinicalTrialsMcpServer
from tests.test_sources_and_engine import _StubFetcher


class TestMcpCliAndSchemas(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)
        self.engine = RadarEngine(
            fetcher=_StubFetcher(),
            now_provider=lambda: self.now,
            sleep_fn=lambda _: None,
        )

    def test_actor_schemas_glama_and_secret_field_rules(self) -> None:
        actor_dir = _PROJECT_ROOT / ".actor"
        for filename in (
            "actor.json",
            "input_schema.json",
            "output_schema.json",
            "dataset_schema.json",
            "pay_per_event_plan.json",
        ):
            path = actor_dir / filename
            self.assertTrue(path.is_file(), f"Missing {path}")
            json.loads(path.read_text(encoding="utf-8"))

        # Verify isSecret fields NEVER specify "default" or "prefill"
        input_schema = json.loads(
            (actor_dir / "input_schema.json").read_text(encoding="utf-8")
        )
        props = input_schema.get("properties", {})
        self.assertIn("openfdaApiKey", props)
        for field_name, field_def in props.items():
            if field_def.get("isSecret") is True:
                self.assertNotIn(
                    "default",
                    field_def,
                    f"isSecret field '{field_name}' must not set 'default'",
                )
                self.assertNotIn(
                    "prefill",
                    field_def,
                    f"isSecret field '{field_name}' must not set 'prefill'",
                )

        # Verify PPE plan alignment
        plan = json.loads(
            (actor_dir / "pay_per_event_plan.json").read_text(encoding="utf-8")
        )
        self.assertEqual(plan["pricingModel"], "PAY_PER_EVENT")
        events = {e["eventName"]: e for e in plan["events"]}
        self.assertIn("apify-actor-start", events)
        self.assertIn("clinicaltrials-api-query", events)
        self.assertIn("openfda-drug-queried", events)
        self.assertIn("clinical-trial-scored", events)
        for ev in events.values():
            self.assertEqual(round(ev["priceUsd"] * 1_000_000), ev["priceMicroUsd"])

        # Verify glama.json maintainer
        glama_path = _PROJECT_ROOT / "glama.json"
        self.assertTrue(glama_path.is_file(), "Missing glama.json")
        glama = json.loads(glama_path.read_text(encoding="utf-8"))
        self.assertIn("allengoldon", glama.get("maintainers", []))

    def test_mcp_stdio_roundtrip(self) -> None:
        server = ClinicalTrialsMcpServer(engine=self.engine)
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "resources/list"},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "resources/read",
                "params": {"uri": "clinical-trials-radar://pricing"},
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "lookup_nct_trial_intel",
                    "arguments": {"nct_ids": ["NCT05550001"]},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "lookup_fda_drug_approvals",
                    "arguments": {"interventions": ["pembrolizumab"]},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "get_clinical_trials_brief",
                    "arguments": {"condition": "non-small cell lung cancer", "phases": ["PHASE3"]},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {"name": "list_intel_sources", "arguments": {}},
            },
        ]
        stdin_buf = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n")
        stdout_buf = io.StringIO()
        server.serve_stdio(stdin=stdin_buf, stdout=stdout_buf)

        responses = [
            json.loads(line)
            for line in stdout_buf.getvalue().splitlines()
            if line.strip()
        ]
        # Notification produces no response -> 8 responses
        self.assertEqual(len(responses), 8)
        self.assertEqual(
            responses[0]["result"]["serverInfo"]["name"],
            "clinical-trials-biotech-radar-mcp",
        )
        tool_names = [t["name"] for t in responses[1]["result"]["tools"]]
        self.assertIn("search_clinical_trials", tool_names)
        self.assertIn("lookup_nct_trial_intel", tool_names)
        self.assertIn("lookup_fda_drug_approvals", tool_names)
        self.assertIn("get_clinical_trials_brief", tool_names)
        self.assertIn("list_intel_sources", tool_names)

        nct_sc = responses[4]["result"]["structuredContent"]
        self.assertEqual(nct_sc["total_returned"], 1)
        self.assertEqual(nct_sc["trials"][0]["nct_id"], "NCT05550001")

        fda_sc = responses[5]["result"]["structuredContent"]
        self.assertEqual(fda_sc["fda_drugs_count"], 1)
        self.assertEqual(fda_sc["fda_drugs"][0]["application_number"], "BLA125514")

        brief_text = responses[6]["result"]["content"][0]["text"]
        self.assertIn("CLINICAL_TRIALS_BRIEF.md", brief_text)
        self.assertIn("NCT05550001", brief_text)

        sources_sc = responses[7]["result"]["structuredContent"]
        self.assertEqual(
            sources_sc["ecosystem"]["apify_store"],
            "https://apify.com/devpulse_labs",
        )

    def test_cli_markdown_mode(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run_cli(
                [
                    "--condition",
                    "non-small cell lung cancer",
                    "--phases",
                    "PHASE3",
                    "--sponsor-classes",
                    "INDUSTRY",
                    "--format",
                    "markdown",
                ],
                engine=self.engine,
            )
        self.assertEqual(rc, 0)
        self.assertIn("NCT05550001", buf.getvalue())
        self.assertIn("CLINICAL_TRIALS_BRIEF.md", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
