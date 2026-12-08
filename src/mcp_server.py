"""JSON-RPC 2.0 stdio Model Context Protocol (MCP) Server for ClinicalTrials.gov v2 & OpenFDA Biotech Radar."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, IO, List, Mapping, Optional

from src import __version__
from src.engine import RadarEngine
from src.models import RadarConfig
from src.sources import get_supported_sources_catalog

MCP_PROTOCOL_VERSION: str = "2024-11-05"
PACKAGE_ROOT: Path = Path(__file__).resolve().parent.parent


def _load_pricing_plan() -> Dict[str, Any]:
    plan_path = PACKAGE_ROOT / ".actor" / "pay_per_event_plan.json"
    if plan_path.is_file():
        return json.loads(plan_path.read_text(encoding="utf-8"))
    return {"pricingModel": "PAY_PER_EVENT", "events": []}


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "search_clinical_trials",
        "description": (
            "Search and score ClinicalTrials.gov v2 studies & OpenFDA Drugs@FDA approvals by "
            "disease condition, target/drug intervention, phase (1-4), recruitment status, "
            "sponsor class (INDUSTRY/NIH), and recent update window."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "condition": {"type": "string", "default": ""},
                "conditions": {"type": "array", "items": {"type": "string"}},
                "intervention": {"type": "string", "default": ""},
                "interventions": {"type": "array", "items": {"type": "string"}},
                "query": {"type": "string", "default": ""},
                "nct_ids": {"type": "array", "items": {"type": "string"}},
                "phases": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Subset of ['EARLY_PHASE1', 'PHASE1', 'PHASE2', 'PHASE3', 'PHASE4'].",
                },
                "statuses": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Defaults to ['RECRUITING', 'ACTIVE_NOT_RECRUITING'].",
                },
                "sponsor_classes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Subset of ['INDUSTRY', 'NIH', 'FED', 'NETWORK', 'OTHER'].",
                },
                "sponsors": {"type": "array", "items": {"type": "string"}},
                "lookback_days": {"type": "integer", "default": 90},
                "enrich_openfda": {"type": "boolean", "default": True},
                "max_pages": {"type": "integer", "default": 2},
                "page_size": {"type": "integer", "default": 25},
                "max_fda_enrichments": {"type": "integer", "default": 8},
                "max_output_items": {"type": "integer", "default": 25},
                "max_budget_usd": {"type": "number"},
            },
        },
    },
    {
        "name": "lookup_nct_trial_intel",
        "description": (
            "Look up one or more exact ClinicalTrials.gov NCT IDs with full readout milestones, "
            "OpenFDA Drugs@FDA cross-checks, and 0-100 commercial urgency & competition scores."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "nct_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of exact NCT identifiers (for example: ['NCT04850235']).",
                },
                "enrich_openfda": {"type": "boolean", "default": True},
                "max_budget_usd": {"type": "number"},
            },
            "required": ["nct_ids"],
        },
    },
    {
        "name": "lookup_fda_drug_approvals",
        "description": (
            "Query OpenFDA Drugs@FDA directly by active ingredient or brand drug name for "
            "NDA/BLA/ANDA approvals, sponsors, pharmacologic class (EPC), and review priority."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "interventions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Drug or active ingredient names (for example: ['pembrolizumab', 'semaglutide']).",
                },
                "max_fda_enrichments": {"type": "integer", "default": 8},
                "max_budget_usd": {"type": "number"},
            },
            "required": ["interventions"],
        },
    },
    {
        "name": "get_clinical_trials_brief",
        "description": (
            "Generate an executive Markdown biotech intelligence brief (CLINICAL_TRIALS_BRIEF.md) "
            "ranking trials by commercial urgency, readout milestones, competitive density, and FDA status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "condition": {"type": "string", "default": ""},
                "intervention": {"type": "string", "default": ""},
                "phases": {"type": "array", "items": {"type": "string"}},
                "statuses": {"type": "array", "items": {"type": "string"}},
                "sponsor_classes": {"type": "array", "items": {"type": "string"}},
                "lookback_days": {"type": "integer", "default": 90},
                "max_output_items": {"type": "integer", "default": 15},
            },
        },
    },
    {
        "name": "list_intel_sources",
        "description": (
            "List official ClinicalTrials.gov v2 & OpenFDA Drugs@FDA API endpoints, "
            "Zero-PII & SSRF compliance policy, and DevPulse Labs ecosystem links."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


RESOURCE_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "uri": "clinical-trials-radar://sources",
        "name": "Official ClinicalTrials.gov v2 & OpenFDA Sources",
        "description": "Official public biotech API endpoints, Zero-PII exclusions, and DevPulse Labs links.",
        "mimeType": "application/json",
    },
    {
        "uri": "clinical-trials-radar://pricing",
        "name": "Pay-Per-Event Pricing Plan",
        "description": "Apify Pay-Per-Event (PPE) event definitions and USD rates.",
        "mimeType": "application/json",
    },
]


class ClinicalTrialsMcpServer:
    """Stateless JSON-RPC 2.0 MCP server wrapping RadarEngine."""

    def __init__(self, engine: Optional[RadarEngine] = None) -> None:
        self._engine = engine or RadarEngine()

    def handle_request(self, request: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        """Process a single JSON-RPC 2.0 request object and return a response dict (or None for notifications)."""
        if not isinstance(request, Mapping):
            return self._error(None, -32600, "Invalid Request: expected JSON object.")

        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") if isinstance(request.get("params"), Mapping) else {}

        if not isinstance(method, str) or not method:
            return self._error(req_id, -32600, "Invalid Request: missing method.")

        if method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self._result(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": "clinical-trials-biotech-radar-mcp",
                        "version": __version__,
                    },
                },
            )

        if method == "ping":
            return self._result(req_id, {})

        if method == "tools/list":
            return self._result(req_id, {"tools": TOOL_DEFINITIONS})

        if method == "tools/call":
            return self._handle_tool_call(req_id, params)

        if method == "resources/list":
            return self._result(req_id, {"resources": RESOURCE_DEFINITIONS})

        if method == "resources/read":
            return self._handle_resource_read(req_id, params)

        return self._error(req_id, -32601, f"Method not found: {method}")

    def _build_config(self, arguments: Mapping[str, Any]) -> RadarConfig:
        return RadarConfig.from_input(
            arguments,
            env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
            env_openfda_api_key=os.environ.get("OPENFDA_API_KEY"),
        )

    def _handle_tool_call(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        tool_name = str(params.get("name") or "").strip()
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            return self._error(req_id, -32602, "Tool arguments must be a JSON object.")

        if tool_name == "list_intel_sources":
            payload = get_supported_sources_catalog()
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, indent=2, ensure_ascii=True),
                        }
                    ],
                    "structuredContent": payload,
                    "isError": False,
                },
            )

        if tool_name == "search_clinical_trials":
            config = self._build_config(arguments)
            result = self._engine.run(config)
            summary = result.to_summary_dict()
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(summary, indent=2, ensure_ascii=True),
                        }
                    ],
                    "structuredContent": summary,
                    "isError": False,
                },
            )

        if tool_name == "lookup_nct_trial_intel":
            merged_args = dict(arguments)
            ncts = merged_args.get("nct_ids") or merged_args.get("nctIds")
            if not ncts:
                return self._error(
                    req_id, -32602, "lookup_nct_trial_intel requires 'nct_ids'."
                )
            merged_args.setdefault("statuses", [])
            merged_args.setdefault("lookback_days", 0)
            config = self._build_config(merged_args)
            result = self._engine.run(config)
            summary = result.to_summary_dict()
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(summary, indent=2, ensure_ascii=True),
                        }
                    ],
                    "structuredContent": summary,
                    "isError": False,
                },
            )

        if tool_name == "lookup_fda_drug_approvals":
            merged_args = dict(arguments)
            intrs = (
                merged_args.get("interventions")
                or merged_args.get("intervention")
                or merged_args.get("drugs")
            )
            if not intrs:
                return self._error(
                    req_id,
                    -32602,
                    "lookup_fda_drug_approvals requires 'interventions'.",
                )
            if isinstance(intrs, str):
                merged_args["intervention"] = intrs
            merged_args["sources"] = ["openfda_drugsfda"]
            merged_args["enrich_openfda"] = True
            config = self._build_config(merged_args)
            result = self._engine.run(config)
            payload = {
                "run_timestamp": result.run_timestamp,
                "fda_drugs_count": len(result.fda_drugs),
                "fda_drugs": [d.to_dict() for d in result.fda_drugs],
                "billing": result.billing,
            }
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, indent=2, ensure_ascii=True),
                        }
                    ],
                    "structuredContent": payload,
                    "isError": False,
                },
            )

        if tool_name == "get_clinical_trials_brief":
            config = self._build_config(arguments)
            result = self._engine.run(config)
            return self._result(
                req_id,
                {
                    "content": [{"type": "text", "text": result.markdown_brief}],
                    "structuredContent": {
                        "run_timestamp": result.run_timestamp,
                        "total_returned": result.total_returned,
                        "billing": result.billing,
                        "markdown_brief": result.markdown_brief,
                    },
                    "isError": False,
                },
            )

        return self._error(req_id, -32602, f"Unknown tool: {tool_name}")

    def _handle_resource_read(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        uri = str(params.get("uri") or "").strip()
        if uri == "clinical-trials-radar://sources":
            text = json.dumps(get_supported_sources_catalog(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "application/json", "text": text}
                    ]
                },
            )
        if uri == "clinical-trials-radar://pricing":
            text = json.dumps(_load_pricing_plan(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "application/json", "text": text}
                    ]
                },
            )
        return self._error(req_id, -32602, f"Unknown resource URI: {uri}")

    def serve_stdio(
        self,
        stdin: Optional[IO[str]] = None,
        stdout: Optional[IO[str]] = None,
    ) -> None:
        """Serve newline-delimited JSON-RPC 2.0 MCP traffic over stdio."""
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout

        for raw_line in in_stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = self._error(None, -32700, f"Parse error: {exc}")
                out_stream.write(json.dumps(resp, ensure_ascii=True) + "\n")
                out_stream.flush()
                continue

            response = self.handle_request(request)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=True) + "\n")
                out_stream.flush()

    @staticmethod
    def _result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }


def run_mcp_stdio(engine: Optional[RadarEngine] = None) -> int:
    server = ClinicalTrialsMcpServer(engine=engine)
    server.serve_stdio()
    return 0
