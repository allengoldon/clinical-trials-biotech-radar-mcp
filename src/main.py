"""Apify Actor and local CLI entrypoint for ClinicalTrials.gov v2 & OpenFDA Biotech Radar."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from src.engine import RadarEngine
from src.mcp_server import run_mcp_stdio
from src.models import DEFAULT_STATUSES, RadarConfig, SUPPORTED_SOURCES


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clinical-trials-biotech-radar-mcp",
        description=(
            "Query official ClinicalTrials.gov v2 and OpenFDA Drugs@FDA APIs with "
            "milestone extraction, 0-100 urgency/competition scoring, and CLINICAL_TRIALS_BRIEF.md."
        ),
    )
    parser.add_argument("--condition", type=str, default="", help="Disease or indication query.")
    parser.add_argument("--conditions", type=str, default="", help="Comma-separated conditions.")
    parser.add_argument("--intervention", type=str, default="", help="Drug/target/intervention query.")
    parser.add_argument("--interventions", type=str, default="", help="Comma-separated interventions.")
    parser.add_argument("--query", type=str, default="", help="Optional general keyword query.")
    parser.add_argument("--nct-ids", type=str, default="", help="Comma-separated exact NCT IDs.")
    parser.add_argument(
        "--phases",
        type=str,
        default="",
        help="Comma-separated phases (e.g. PHASE2,PHASE3).",
    )
    parser.add_argument(
        "--statuses",
        type=str,
        default=",".join(DEFAULT_STATUSES),
        help="Comma-separated recruitment statuses (empty string disables filter).",
    )
    parser.add_argument(
        "--sponsor-classes",
        type=str,
        default="",
        help="Comma-separated sponsor classes: INDUSTRY,NIH,FED,NETWORK,OTHER.",
    )
    parser.add_argument(
        "--sponsors",
        type=str,
        default="",
        help="Comma-separated sponsor organization name substrings.",
    )
    parser.add_argument(
        "--lookback-days",
        type=int,
        default=90,
        help="Filter studies updated within the last N days (0 = all dates).",
    )
    parser.add_argument(
        "--sources",
        type=str,
        default=",".join(SUPPORTED_SOURCES),
        help="Comma-separated sources: clinicaltrials_gov,openfda_drugsfda.",
    )
    parser.add_argument(
        "--no-openfda",
        action="store_true",
        help="Disable OpenFDA Drugs@FDA cross-enrichment.",
    )
    parser.add_argument("--max-pages", type=int, default=2, help="Max ClinicalTrials pages (1-5).")
    parser.add_argument("--page-size", type=int, default=25, help="Page size (5-50).")
    parser.add_argument(
        "--max-fda-enrichments",
        type=int,
        default=8,
        help="Max OpenFDA drug lookups (0-20).",
    )
    parser.add_argument(
        "--max-output-items",
        type=int,
        default=25,
        help="Max scored trials to emit (1-200).",
    )
    parser.add_argument(
        "--openfda-api-key",
        type=str,
        default="",
        help="Optional OpenFDA API key (or set OPENFDA_API_KEY env var).",
    )
    parser.add_argument(
        "--max-budget-usd",
        type=float,
        default=None,
        help="Optional finite PPE budget cap in USD.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Stdout format for local CLI execution.",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="Optional file path to write full JSON summary.",
    )
    parser.add_argument(
        "--output-md",
        type=str,
        default=None,
        help="Optional file path to write CLINICAL_TRIALS_BRIEF.md.",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Run as a JSON-RPC 2.0 stdio Model Context Protocol (MCP) server.",
    )
    return parser


def _config_from_cli_args(args: argparse.Namespace) -> RadarConfig:
    raw: Dict[str, Any] = {
        "condition": args.condition,
        "conditions": args.conditions,
        "intervention": args.intervention,
        "interventions": args.interventions,
        "query": args.query,
        "nct_ids": args.nct_ids,
        "phases": args.phases,
        "statuses": args.statuses,
        "sponsor_classes": args.sponsor_classes,
        "sponsors": args.sponsors,
        "lookback_days": args.lookback_days,
        "sources": args.sources,
        "enrich_openfda": not args.no_openfda,
        "max_pages": args.max_pages,
        "page_size": args.page_size,
        "max_fda_enrichments": args.max_fda_enrichments,
        "max_output_items": args.max_output_items,
        "openfda_api_key": args.openfda_api_key,
    }
    if args.max_budget_usd is not None:
        raw["max_budget_usd"] = args.max_budget_usd

    return RadarConfig.from_input(
        raw,
        env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
        env_openfda_api_key=os.environ.get("OPENFDA_API_KEY"),
    )


def run_cli(
    argv: Optional[Sequence[str]] = None,
    engine: Optional[RadarEngine] = None,
) -> int:
    """Execute the standalone CLI or MCP stdio server."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.mcp:
        return run_mcp_stdio(engine=engine)

    config = _config_from_cli_args(args)
    active_engine = engine or RadarEngine()
    result = active_engine.run(config)
    summary = result.to_summary_dict()

    if args.output_json:
        out_json = Path(args.output_json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(summary, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )

    if args.output_md:
        out_md = Path(args.output_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(result.markdown_brief, encoding="utf-8")

    if args.format == "markdown":
        sys.stdout.write(result.markdown_brief)
    else:
        sys.stdout.write(json.dumps(summary, indent=2, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


async def run_apify_actor() -> None:
    """Run inside the Apify platform runtime with PPE charging and Dataset/KV outputs."""
    from apify import Actor  # type: ignore[import-not-found]

    async with Actor:
        raw_input = await Actor.get_input() or {}
        config = RadarConfig.from_input(
            raw_input,
            env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
            env_openfda_api_key=os.environ.get("OPENFDA_API_KEY"),
        )
        engine = RadarEngine()
        result = await asyncio.to_thread(engine.run, config)

        charge_fn = getattr(Actor, "charge", None)
        if callable(charge_fn):
            for event_name, count in result.billing.get("events", {}).items():
                if count > 0:
                    try:
                        await charge_fn(event_name=event_name, count=int(count))
                    except Exception as exc:  # pragma: no cover - platform SDK fallback
                        Actor.log.warning(
                            f"PPE charge warning for {event_name} x{count}: {exc}"
                        )

        if result.trials:
            await Actor.push_data([t.to_dict() for t in result.trials])

        await Actor.set_value("OUTPUT", result.to_summary_dict())
        await Actor.set_value(
            "CLINICAL_TRIALS_BRIEF.md",
            result.markdown_brief,
            content_type="text/markdown",
        )
        Actor.log.info(
            f"Completed ClinicalTrials & OpenFDA Radar run: scanned={result.total_scanned}, "
            f"returned={result.total_returned}, total_usd={result.billing.get('total_usd')}"
        )


def _should_use_apify_runtime(argv: Sequence[str]) -> bool:
    if argv:
        return False
    if os.environ.get("APIFY_IS_AT_HOME", "").strip().lower() in ("1", "true", "yes"):
        return True
    try:
        import apify  # noqa: F401  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(os.environ.get("APIFY_DEFAULT_KEY_VALUE_STORE_ID"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    if _should_use_apify_runtime(effective_argv):
        asyncio.run(run_apify_actor())
        return 0
    return run_cli(effective_argv)


if __name__ == "__main__":
    raise SystemExit(main())
