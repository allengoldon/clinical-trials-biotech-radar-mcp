"""Core orchestration, milestone parsing, 0-100 commercial urgency & competition scoring, and CLINICAL_TRIALS_BRIEF.md generator."""

from __future__ import annotations

import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from src.billing import (
    BillingLedger,
    EVENT_ACTOR_START,
    EVENT_CLINICALTRIALS_QUERY,
    EVENT_OPENFDA_QUERY,
    EVENT_TRIAL_SCORED,
)
from src.fetcher import FetchError, SafeHttpFetcher
from src.models import (
    ClinicalTrialRecord,
    FdaApplicationSummary,
    RadarConfig,
    RadarRunResult,
    SOURCE_LABELS,
    SourceExecutionStat,
)
from src.sources import (
    _clean_drug_candidate_name,
    fetch_clinicaltrials_by_nct,
    fetch_clinicaltrials_pages,
    fetch_openfda_drug_approvals,
    filter_trial_record,
    format_utc_iso,
    is_queryable_drug_term,
    parse_date_utc,
)


def compute_trial_milestones_and_urgency(
    record: ClinicalTrialRecord,
    now: datetime,
) -> ClinicalTrialRecord:
    """Compute trial milestone dates/deltas and deterministic 0-100 commercial urgency score."""
    today = now.date()

    days_to_primary: Optional[int] = None
    if record.primary_completion_date:
        pcd_dt = parse_date_utc(record.primary_completion_date)
        if pcd_dt is not None:
            days_to_primary = (pcd_dt.date() - today).days

    days_since_update: Optional[int] = None
    if record.last_update_post_date:
        upd_dt = parse_date_utc(record.last_update_post_date)
        if upd_dt is not None:
            days_since_update = max(0, (today - upd_dt.date()).days)

    record.days_to_primary_completion = days_to_primary
    record.days_since_last_update = days_since_update

    closed_statuses = {"COMPLETED", "TERMINATED", "WITHDRAWN", "SUSPENDED"}
    if record.overall_status in closed_statuses:
        record.milestone_stage = "COMPLETED_OR_CLOSED"
    elif days_to_primary is not None and days_to_primary <= 90:
        record.milestone_stage = "IMMINENT_READOUT_90D"
    elif days_to_primary is not None and days_to_primary <= 180:
        record.milestone_stage = "UPCOMING_READOUT_180D"
    elif days_to_primary is not None and days_to_primary <= 365:
        record.milestone_stage = "MID_TERM_READOUT_12M"
    else:
        record.milestone_stage = "ACTIVE_ENROLLING"

    # 1. Clinical phase & regulatory maturity (up to 30 pts)
    phases_set = {p.upper() for p in record.phases}
    if "PHASE3" in phases_set:
        phase_pts = 30.0
    elif "PHASE4" in phases_set:
        phase_pts = 24.0
    elif "PHASE2" in phases_set and "PHASE1" in phases_set:
        phase_pts = 18.0
    elif "PHASE2" in phases_set:
        phase_pts = 22.0
    elif "PHASE1" in phases_set:
        phase_pts = 14.0
    elif "EARLY_PHASE1" in phases_set:
        phase_pts = 8.0
    else:
        phase_pts = 5.0

    # 2. Sponsor type & trial scale (up to 25 pts)
    spons_class = record.lead_sponsor_class.upper()
    if spons_class == "INDUSTRY":
        sponsor_pts = 14.0
    elif spons_class in ("NIH", "FED", "NETWORK", "OTHER_GOV"):
        sponsor_pts = 9.0
    else:
        sponsor_pts = 5.0

    if any(c.get("class", "").upper() == "INDUSTRY" for c in record.collaborators):
        sponsor_pts += 4.0

    enroll = record.enrollment_count or 0
    if enroll >= 500:
        scale_pts = 7.0
    elif enroll >= 150:
        scale_pts = 5.0
    elif enroll >= 50:
        scale_pts = 3.0
    elif enroll > 0:
        scale_pts = 1.0
    else:
        scale_pts = 0.0
    sponsor_scale_pts = min(25.0, sponsor_pts + scale_pts)

    # 3. Milestone proximity & update momentum (up to 25 pts)
    if record.overall_status in closed_statuses:
        readout_pts = 4.0
    elif days_to_primary is not None:
        if days_to_primary <= 0:
            readout_pts = 13.0
        elif days_to_primary <= 90:
            readout_pts = 15.0
        elif days_to_primary <= 180:
            readout_pts = 12.0
        elif days_to_primary <= 365:
            readout_pts = 8.0
        else:
            readout_pts = 4.0
    else:
        readout_pts = 3.0

    if days_since_update is None:
        recency_pts = 2.0
    elif days_since_update <= 14:
        recency_pts = 10.0
    elif days_since_update <= 30:
        recency_pts = 7.0
    elif days_since_update <= 90:
        recency_pts = 4.0
    else:
        recency_pts = 1.0
    milestone_momentum_pts = min(25.0, readout_pts + recency_pts)

    # 4. Recruitment activity & FDA regulatory linkage (up to 20 pts)
    status_upper = record.overall_status.upper()
    if status_upper == "ACTIVE_NOT_RECRUITING":
        status_pts = 12.0
    elif status_upper == "RECRUITING":
        status_pts = 10.0
    elif status_upper == "NOT_YET_RECRUITING":
        status_pts = 7.0
    elif status_upper == "ENROLLING_BY_INVITATION":
        status_pts = 6.0
    elif status_upper == "COMPLETED":
        status_pts = 5.0
    else:
        status_pts = 2.0

    fda_pts = 0.0
    if record.is_fda_regulated_drug:
        fda_pts += 4.0
    if record.fda_approved_match:
        fda_pts += 4.0
    regulatory_recruitment_pts = min(20.0, status_pts + fda_pts)

    urgency = round(
        min(
            100.0,
            phase_pts + sponsor_scale_pts + milestone_momentum_pts + regulatory_recruitment_pts,
        ),
        1,
    )
    record.commercial_urgency_score = urgency
    record.score_breakdown = {
        "phase_maturity_pts": round(phase_pts, 1),
        "sponsor_scale_pts": round(sponsor_scale_pts, 1),
        "milestone_momentum_pts": round(milestone_momentum_pts, 1),
        "regulatory_recruitment_pts": round(regulatory_recruitment_pts, 1),
    }

    is_active = status_upper in (
        "RECRUITING",
        "ACTIVE_NOT_RECRUITING",
        "NOT_YET_RECRUITING",
        "ENROLLING_BY_INVITATION",
    )
    imminent_phase3 = (
        "PHASE3" in phases_set
        and is_active
        and days_to_primary is not None
        and days_to_primary <= 180
    )
    if urgency >= 75.0 or imminent_phase3:
        record.commercial_priority_tier = "P0_IMMINENT_CATALYST"
    elif urgency >= 55.0:
        record.commercial_priority_tier = "P1_HIGH_MOMENTUM"
    elif urgency >= 35.0:
        record.commercial_priority_tier = "P2_PIPELINE_WATCH"
    else:
        record.commercial_priority_tier = "P3_EARLY_DISCOVERY"

    return record


def score_cohort_competitive_density(
    records: Sequence[ClinicalTrialRecord],
) -> Dict[str, Any]:
    """Score 0-100 competitive density per condition cohort and return landscape stats."""
    if not records:
        return {
            "total_trials": 0,
            "industry_sponsored_count": 0,
            "nih_sponsored_count": 0,
            "phase3_count": 0,
            "imminent_readout_180d_count": 0,
            "fda_approved_drug_match_count": 0,
            "top_conditions": [],
            "top_sponsors": [],
        }

    # Group peers by primary condition (normalized lowercase)
    condition_groups: Dict[str, List[ClinicalTrialRecord]] = {}
    for rec in records:
        key = rec.conditions[0].strip().lower() if rec.conditions else "__general__"
        condition_groups.setdefault(key, []).append(rec)

    for rec in records:
        key = rec.conditions[0].strip().lower() if rec.conditions else "__general__"
        peers = condition_groups.get(key) or list(records)
        peer_count = len(peers)
        industry_peers = sum(
            1 for p in peers if p.lead_sponsor_class.upper() == "INDUSTRY"
        )
        late_stage_peers = sum(
            1
            for p in peers
            if any(ph in ("PHASE2", "PHASE3", "PHASE4") for ph in p.phases)
        )
        fda_peers = sum(1 for p in peers if p.fda_approved_match)

        volume_pts = min(35.0, peer_count * 3.5)
        industry_pts = min(
            25.0,
            (industry_peers / max(1, peer_count)) * 20.0
            + min(5.0, float(industry_peers)),
        )
        late_pts = min(25.0, late_stage_peers * 4.0)
        incumbent_pts = 15.0 if fda_peers >= 3 else float(fda_peers) * 5.0

        density = round(
            min(100.0, volume_pts + industry_pts + late_pts + incumbent_pts),
            1,
        )
        rec.competitive_density_score = density
        if density >= 70.0:
            rec.competitive_density_tier = "HIGH_CROWDED"
        elif density >= 40.0:
            rec.competitive_density_tier = "MODERATE_COMPETITION"
        else:
            rec.competitive_density_tier = "WHITE_SPACE_EMERGING"

        rec.composite_signal_score = round(
            0.75 * rec.commercial_urgency_score + 0.25 * density,
            1,
        )

    cond_counter: Counter[str] = Counter()
    sponsor_counter: Counter[str] = Counter()
    for rec in records:
        for cond in rec.conditions[:3]:
            cond_counter[cond] += 1
        if rec.lead_sponsor_name:
            sponsor_counter[rec.lead_sponsor_name] += 1

    return {
        "total_trials": len(records),
        "industry_sponsored_count": sum(
            1 for r in records if r.lead_sponsor_class.upper() == "INDUSTRY"
        ),
        "nih_sponsored_count": sum(
            1 for r in records if r.lead_sponsor_class.upper() == "NIH"
        ),
        "phase3_count": sum(1 for r in records if "PHASE3" in r.phases),
        "imminent_readout_180d_count": sum(
            1
            for r in records
            if r.milestone_stage in ("IMMINENT_READOUT_90D", "UPCOMING_READOUT_180D")
        ),
        "fda_approved_drug_match_count": sum(1 for r in records if r.fda_approved_match),
        "top_conditions": [
            {"condition": name, "count": cnt}
            for name, cnt in cond_counter.most_common(8)
        ],
        "top_sponsors": [
            {"sponsor": name, "count": cnt}
            for name, cnt in sponsor_counter.most_common(8)
        ],
    }


def deduplicate_trials(
    records: Sequence[ClinicalTrialRecord],
) -> Tuple[List[ClinicalTrialRecord], int]:
    """Collapse duplicate NCT IDs deterministically."""
    deduped: Dict[str, ClinicalTrialRecord] = {}
    removed = 0
    for rec in records:
        key = rec.nct_id.strip().upper()
        if key in deduped:
            removed += 1
        else:
            deduped[key] = rec
    return list(deduped.values()), removed


def build_clinical_trials_brief(
    run_timestamp: str,
    config: RadarConfig,
    landscape_summary: Dict[str, Any],
    source_stats: Sequence[SourceExecutionStat],
    trials: Sequence[ClinicalTrialRecord],
    fda_drugs: Sequence[FdaApplicationSummary],
    billing: Dict[str, Any],
    duplicates_removed: int,
) -> str:
    """Render an executive biotech intelligence Markdown brief (`CLINICAL_TRIALS_BRIEF.md`)."""
    p0_count = sum(1 for t in trials if t.commercial_priority_tier == "P0_IMMINENT_CATALYST")
    p1_count = sum(1 for t in trials if t.commercial_priority_tier == "P1_HIGH_MOMENTUM")
    industry_count = sum(1 for t in trials if t.lead_sponsor_class.upper() == "INDUSTRY")
    nih_count = sum(1 for t in trials if t.lead_sponsor_class.upper() == "NIH")
    phase3_count = sum(1 for t in trials if "PHASE3" in t.phases)
    imminent_count = sum(
        1
        for t in trials
        if t.milestone_stage in ("IMMINENT_READOUT_90D", "UPCOMING_READOUT_180D")
    )
    fda_match_count = sum(1 for t in trials if t.fda_approved_match)

    lines: List[str] = [
        "# ClinicalTrials.gov v2 & OpenFDA Biotech Intelligence Brief (`CLINICAL_TRIALS_BRIEF.md`)",
        "",
        f"- **Generated (UTC):** `{run_timestamp}`",
        f"- **Sources:** `{', '.join(config.sources)}`",
        (
            f"- **Filters:** Condition=`{', '.join(config.all_conditions) or 'ALL'}` | "
            f"Intervention=`{', '.join(config.all_interventions) or 'ALL'}` | "
            f"Phases=`{', '.join(config.phases) or 'ALL'}` | "
            f"Statuses=`{', '.join(config.statuses) or 'ALL'}` | "
            f"SponsorClass=`{', '.join(config.sponsor_classes) or 'ALL'}` | "
            f"LookbackDays=`{config.lookback_days}`"
        ),
        (
            f"- **Returned Trials:** `{len(trials)}` (Industry: `{industry_count}`, NIH: `{nih_count}`, "
            f"Phase 3: `{phase3_count}`, Imminent Readouts <=180d: `{imminent_count}`, "
            f"OpenFDA Approved Drug Match: `{fda_match_count}`, Deduplicated: `{duplicates_removed}`)"
        ),
        f"- **Priority Breakdown:** `P0_IMMINENT_CATALYST={p0_count}` | `P1_HIGH_MOMENTUM={p1_count}`",
        f"- **PPE Billing Summary:** `${billing.get('total_usd', 0.0):.6f} USD` (budget stopped: `{billing.get('budget_stopped', False)}`)",
        "",
        "## Source Coverage",
        "",
        "| Source | Status | Requests | Raw Scanned | Matched | Duration (ms) |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]

    for stat in source_stats:
        err_suffix = f" ({stat.error[:60]})" if stat.error else ""
        lines.append(
            f"| {stat.source_name} | {stat.status}{err_suffix} | {stat.requests_made} | "
            f"{stat.raw_records_scanned} | {stat.matched_records} | {stat.duration_ms} |"
        )

    top_conds = landscape_summary.get("top_conditions") or []
    top_sponsors = landscape_summary.get("top_sponsors") or []
    if top_conds or top_sponsors:
        lines.extend(["", "## Competitive Landscape Snapshot", ""])
        if top_conds:
            cond_line = ", ".join(f"`{c['condition']}` ({c['count']})" for c in top_conds[:5])
            lines.append(f"- **Top Indications in Cohort:** {cond_line}")
        if top_sponsors:
            spons_line = ", ".join(
                f"{s['sponsor']} ({s['count']})" for s in top_sponsors[:5]
            )
            lines.append(f"- **Most Active Sponsors:** {spons_line}")

    lines.extend(["", "## Prioritized Clinical Trial & Catalyst Matrix", ""])
    if not trials:
        lines.append(
            "_No matching clinical trials found for the configured filters. "
            "Try expanding lookbackDays, clearing phase/sponsor filters, or broadening condition/intervention terms._"
        )
    else:
        lines.extend(
            [
                "| # | Urgency | Competition | Tier | NCT ID | Phase(s) | Status | Lead Sponsor (Class) | Primary Readout (Days) | FDA Match |",
                "| ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for idx, t in enumerate(trials, start=1):
            phase_str = "/".join(t.phases) if t.phases else "N/A"
            spons_str = f"{t.lead_sponsor_name or 'Unknown'} ({t.lead_sponsor_class})".replace("|", "/")
            if t.primary_completion_date:
                pcd_str = (
                    f"{t.primary_completion_date} ({t.days_to_primary_completion}d)"
                    if t.days_to_primary_completion is not None
                    else t.primary_completion_date
                )
            else:
                pcd_str = "N/A"
            lines.append(
                f"| {idx} | {t.commercial_urgency_score:.1f} | {t.competitive_density_score:.1f} | "
                f"`{t.commercial_priority_tier}` | [{t.nct_id}]({t.trial_url}) | {phase_str} | "
                f"{t.overall_status} | {spons_str} | {pcd_str} | "
                f"{'YES' if t.fda_approved_match else 'no'} |"
            )

        lines.extend(["", "## Top-15 Clinical Trial Intelligence Cards", ""])
        for idx, t in enumerate(trials[:15], start=1):
            cond_str = ", ".join(t.conditions[:4]) or "N/A"
            intr_str = ", ".join(t.intervention_names[:5]) or "N/A"
            collab_str = (
                ", ".join(f"{c['name']} ({c['class']})" for c in t.collaborators[:3])
                or "None"
            )
            outcome_str = (
                f"{t.primary_outcomes[0]['measure']} ({t.primary_outcomes[0]['time_frame'] or 'N/A'})"
                if t.primary_outcomes
                else "Not specified"
            )
            fda_apps_str = (
                "; ".join(
                    f"{a['application_number']} ({a['sponsor_name']}, latest {a['latest_submission_type']} {a['latest_submission_status']} {a['latest_submission_date'] or 'N/A'})"
                    for a in t.fda_applications[:3]
                )
                if t.fda_applications
                else "No matching NDA/BLA/ANDA record found in OpenFDA Drugs@FDA"
            )
            lines.extend(
                [
                    f"### {idx}. {t.nct_id} — {t.brief_title or 'Clinical Study'}",
                    (
                        f"- **Commercial Urgency:** `{t.commercial_urgency_score:.1f}/100` (`{t.commercial_priority_tier}`) | "
                        f"**Competitive Density:** `{t.competitive_density_score:.1f}/100` (`{t.competitive_density_tier}`)"
                    ),
                    (
                        f"- **Sponsor / Collaborators:** {t.lead_sponsor_name or 'Unknown'} (`{t.lead_sponsor_class}`) | "
                        f"Collaborators: {collab_str}"
                    ),
                    (
                        f"- **Design / Scale:** Phases=`{', '.join(t.phases) or 'N/A'}` | Status=`{t.overall_status}` | "
                        f"Enrollment=`{t.enrollment_count if t.enrollment_count is not None else 'N/A'}` ({t.enrollment_type or 'N/A'}) | "
                        f"Sites=`{t.location_count}` across `{', '.join(t.location_countries[:6]) or 'N/A'}`"
                    ),
                    f"- **Conditions:** {cond_str}",
                    f"- **Interventions / Targets:** {intr_str}",
                    (
                        f"- **Milestones:** Stage=`{t.milestone_stage}` | Start=`{t.start_date or 'N/A'}` | "
                        f"Primary Completion=`{t.primary_completion_date or 'N/A'}` (`days={t.days_to_primary_completion}`) | "
                        f"Last Updated=`{t.last_update_post_date or 'N/A'}` (`{t.days_since_last_update}d ago`)"
                    ),
                    f"- **Primary Endpoint:** {outcome_str}",
                    f"- **OpenFDA Drugs@FDA Linkage (`{t.fda_regulatory_status}`):** {fda_apps_str}",
                    f"- **Official Record:** {t.trial_url}",
                    "",
                ]
            )

    if fda_drugs:
        lines.extend(["## OpenFDA Drugs@FDA Matched Applications", ""])
        lines.append("| Application # | Sponsor | Brand Name(s) | Active Ingredients | Latest Submission | Priority |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for d in fda_drugs[:12]:
            lines.append(
                f"| [{d.application_number}]({d.fda_url}) | {d.sponsor_name or 'N/A'} | "
                f"{', '.join(d.brand_names[:2]) or 'N/A'} | {', '.join(d.active_ingredients[:2]) or 'N/A'} | "
                f"{d.latest_submission_type} {d.latest_submission_status} ({d.latest_submission_date or 'N/A'}) | "
                f"{d.review_priority or 'N/A'} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Compliance & Governance",
            "",
            "- **Zero-PII Extraction:** Excludes `responsibleParty`, `overallOfficials`, `centralContacts`, and `locations[].contacts`; extracts organization-level sponsors and trial milestones only.",
            "- **SSRF-Hardened Networking:** Strictly allows HTTPS port `443` to `clinicaltrials.gov` and `api.fda.gov` with public-IP DNS verification.",
            "",
            "## DevPulse Labs MCP & Apify Ecosystem",
            "",
            "- **Hosted Apify Store & Cloud MCP Actors:** Explore our full suite of zero-PII public intelligence Actors at [https://apify.com/devpulse_labs](https://apify.com/devpulse_labs).",
            "- **Build Your Own Production MCP Server:** Get our **MCP Production Starter Kit ($29/$49)** (5 Python & TypeScript MCP templates with SSRF protection, rate limiting, and micro-USD budget circuit breakers) at [https://havsoul.gumroad.com/l/mcp-production-starter-kit](https://havsoul.gumroad.com/l/mcp-production-starter-kit).",
        ]
    )

    return "\n".join(lines).rstrip() + "\n"


class RadarEngine:
    """Coordinates ClinicalTrials.gov v2 & OpenFDA Drugs@FDA polling, PPE billing, scoring, and brief generation."""

    def __init__(
        self,
        fetcher: Optional[SafeHttpFetcher] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
        charge_callback: Optional[Callable[[str, int], None]] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._fetcher = fetcher
        self._now_provider = now_provider or (lambda: datetime.now(timezone.utc))
        self._charge_callback = charge_callback
        self._sleep = sleep_fn

    def run(self, config: RadarConfig) -> RadarRunResult:
        now = self._now_provider().astimezone(timezone.utc)
        run_timestamp = format_utc_iso(now) or ""
        fetcher = self._fetcher or SafeHttpFetcher(
            timeout_seconds=config.timeout_seconds,
            sleep_fn=self._sleep,
        )
        ledger = BillingLedger(
            max_budget_usd=config.max_budget_usd,
            charge_callback=self._charge_callback,
        )

        source_stats: List[SourceExecutionStat] = []
        collected_trials: List[ClinicalTrialRecord] = []
        total_available_api: Optional[int] = None
        total_scanned = 0

        if not ledger.charge(EVENT_ACTOR_START, 1):
            for src in config.sources:
                source_stats.append(
                    SourceExecutionStat(
                        source=src,
                        source_name=SOURCE_LABELS.get(src, src),
                        status="budget_stopped",
                        error="Budget exhausted before actor start.",
                    )
                )
            billing_dict = ledger.to_dict()
            brief = build_clinical_trials_brief(
                run_timestamp, config, {}, source_stats, [], [], billing_dict, 0
            )
            return RadarRunResult(
                run_timestamp=run_timestamp,
                query_summary=self._query_summary(config),
                total_available_api=None,
                total_scanned=0,
                total_matched_before_limit=0,
                duplicates_removed=0,
                total_returned=0,
                budget_stopped=True,
                landscape_summary={},
                source_stats=source_stats,
                billing=billing_dict,
                trials=[],
                fda_drugs=[],
                markdown_brief=brief,
            )

        # 1. ClinicalTrials.gov v2 polling (targeted NCT IDs or paginated search)
        if "clinicaltrials_gov" in config.sources:
            t0 = time.monotonic()
            ct_requests = 0
            ct_raw = 0
            ct_matched = 0
            ct_status = "ok"
            ct_error: Optional[str] = None
            try:
                if config.nct_ids:
                    for nct_id in config.nct_ids:
                        if not ledger.can_afford(EVENT_CLINICALTRIALS_QUERY, 1):
                            ct_status = "budget_stopped"
                            break
                        ledger.charge(EVENT_CLINICALTRIALS_QUERY, 1)
                        ct_requests += 1
                        rec = fetch_clinicaltrials_by_nct(fetcher, nct_id)
                        if rec is not None:
                            ct_raw += 1
                            if filter_trial_record(rec, config, now):
                                collected_trials.append(rec)
                                ct_matched += 1
                else:
                    def _can_ct_query() -> bool:
                        return ledger.can_afford(EVENT_CLINICALTRIALS_QUERY, 1)

                    def _on_ct_query() -> None:
                        nonlocal ct_requests
                        ledger.charge(EVENT_CLINICALTRIALS_QUERY, 1)
                        ct_requests += 1

                    fetched, avail, pages = fetch_clinicaltrials_pages(
                        fetcher=fetcher,
                        config=config,
                        now=now,
                        can_query_callback=_can_ct_query,
                        on_query_charged=_on_ct_query,
                    )
                    total_available_api = avail
                    ct_raw += len(fetched)
                    for rec in fetched:
                        if filter_trial_record(rec, config, now):
                            collected_trials.append(rec)
                            ct_matched += 1
                    if pages < config.max_pages and not ledger.can_afford(
                        EVENT_CLINICALTRIALS_QUERY, 1
                    ):
                        ct_status = "budget_stopped"
            except FetchError as exc:
                ct_status = "partial" if collected_trials else "error"
                ct_error = str(exc)

            total_scanned += ct_raw
            source_stats.append(
                SourceExecutionStat(
                    source="clinicaltrials_gov",
                    source_name=SOURCE_LABELS["clinicaltrials_gov"],
                    status=ct_status,
                    requests_made=ct_requests,
                    raw_records_scanned=ct_raw,
                    matched_records=ct_matched,
                    duration_ms=int((time.monotonic() - t0) * 1000),
                    error=ct_error,
                )
            )

        deduped_trials, duplicates_removed = deduplicate_trials(collected_trials)

        # 2. OpenFDA Drugs@FDA cross-enrichment (or standalone drug lookup)
        fda_cache: Dict[str, List[FdaApplicationSummary]] = {}
        all_fda_drugs: List[FdaApplicationSummary] = []
        seen_app_nos = set()

        if "openfda_drugsfda" in config.sources and (
            config.enrich_openfda or "clinicaltrials_gov" not in config.sources
        ):
            t0 = time.monotonic()
            fda_requests = 0
            fda_raw = 0
            fda_matched = 0
            fda_status = "ok"
            fda_error: Optional[str] = None

            # Collect unique candidate drug/intervention names
            candidate_terms: List[str] = []
            seen_terms = set()

            for term in config.all_interventions:
                clean = _clean_drug_candidate_name(term)
                if clean and is_queryable_drug_term(clean) and clean.lower() not in seen_terms:
                    seen_terms.add(clean.lower())
                    candidate_terms.append(clean)

            for rec in deduped_trials:
                for intr in rec.interventions:
                    itype = intr.get("type", "").upper()
                    iname = intr.get("name", "")
                    if itype in ("DRUG", "BIOLOGICAL", "COMBINATION_PRODUCT", "GENETIC", "OTHER"):
                        clean = _clean_drug_candidate_name(iname)
                        if clean and is_queryable_drug_term(clean) and clean.lower() not in seen_terms:
                            seen_terms.add(clean.lower())
                            candidate_terms.append(clean)

            for term in candidate_terms[: config.max_fda_enrichments]:
                if not ledger.can_afford(EVENT_OPENFDA_QUERY, 1):
                    fda_status = "budget_stopped"
                    break
                ledger.charge(EVENT_OPENFDA_QUERY, 1)
                fda_requests += 1
                try:
                    apps = fetch_openfda_drug_approvals(
                        fetcher,
                        term,
                        limit=5,
                        api_key=config.openfda_api_key,
                    )
                    fda_cache[term.lower()] = apps
                    fda_raw += len(apps)
                    if apps:
                        fda_matched += len(apps)
                        for app in apps:
                            if app.application_number not in seen_app_nos:
                                seen_app_nos.add(app.application_number)
                                all_fda_drugs.append(app)
                except FetchError as exc:
                    fda_status = "partial"
                    fda_error = str(exc)

            if config.max_fda_enrichments == 0:
                fda_status = "skipped"

            source_stats.append(
                SourceExecutionStat(
                    source="openfda_drugsfda",
                    source_name=SOURCE_LABELS["openfda_drugsfda"],
                    status=fda_status,
                    requests_made=fda_requests,
                    raw_records_scanned=fda_raw,
                    matched_records=fda_matched,
                    duration_ms=int((time.monotonic() - t0) * 1000),
                    error=fda_error,
                )
            )

            # Attach matched OpenFDA records back to trials
            for rec in deduped_trials:
                matched_apps: List[FdaApplicationSummary] = []
                rec_seen = set()
                for iname in rec.intervention_names:
                    clean = _clean_drug_candidate_name(iname).lower()
                    if clean in fda_cache:
                        for app in fda_cache[clean]:
                            if app.application_number not in rec_seen:
                                rec_seen.add(app.application_number)
                                matched_apps.append(app)
                if matched_apps:
                    rec.fda_approved_match = True
                    rec.fda_regulatory_status = "FDA_DRUGSFDA_MATCHED"
                    rec.fda_applications = [a.to_dict() for a in matched_apps[:5]]
                    if "openfda_drugsfda" not in rec.sources:
                        rec.sources.append("openfda_drugsfda")
                elif fda_requests > 0:
                    rec.fda_regulatory_status = "NO_DRUGSFDA_APPROVAL_MATCH"

        # 3. Compute milestones, 0-100 commercial urgency, and cohort competitive density
        for rec in deduped_trials:
            compute_trial_milestones_and_urgency(rec, now)

        landscape_summary = score_cohort_competitive_density(deduped_trials)

        deduped_trials.sort(
            key=lambda r: (
                -r.commercial_urgency_score,
                -r.composite_signal_score,
                r.days_to_primary_completion if r.days_to_primary_completion is not None else 999999,
                r.nct_id,
            )
        )

        # 4. Enforce maxOutputItems and PPE emission budget cap
        total_matched_before_limit = len(deduped_trials)
        capped = deduped_trials[: config.max_output_items]
        emitted_trials: List[ClinicalTrialRecord] = []
        for rec in capped:
            if not ledger.charge(EVENT_TRIAL_SCORED, 1):
                break
            emitted_trials.append(rec)

        billing_dict = ledger.to_dict()
        brief = build_clinical_trials_brief(
            run_timestamp=run_timestamp,
            config=config,
            landscape_summary=landscape_summary,
            source_stats=source_stats,
            trials=emitted_trials,
            fda_drugs=all_fda_drugs,
            billing=billing_dict,
            duplicates_removed=duplicates_removed,
        )

        return RadarRunResult(
            run_timestamp=run_timestamp,
            query_summary=self._query_summary(config),
            total_available_api=total_available_api,
            total_scanned=total_scanned,
            total_matched_before_limit=total_matched_before_limit,
            duplicates_removed=duplicates_removed,
            total_returned=len(emitted_trials),
            budget_stopped=ledger.budget_stopped,
            landscape_summary=landscape_summary,
            source_stats=source_stats,
            billing=billing_dict,
            trials=emitted_trials,
            fda_drugs=all_fda_drugs,
            markdown_brief=brief,
        )

    @staticmethod
    def _query_summary(config: RadarConfig) -> Dict[str, Any]:
        return {
            "conditions": list(config.all_conditions),
            "interventions": list(config.all_interventions),
            "query": config.query,
            "nct_ids": list(config.nct_ids),
            "phases": list(config.phases),
            "statuses": list(config.statuses),
            "sponsor_classes": list(config.sponsor_classes),
            "sponsors": list(config.sponsors),
            "lookback_days": config.lookback_days,
            "sources": list(config.sources),
            "enrich_openfda": config.enrich_openfda,
            "max_output_items": config.max_output_items,
        }
