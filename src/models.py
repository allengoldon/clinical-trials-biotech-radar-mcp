"""Data models and input normalization for ClinicalTrials.gov v2 & OpenFDA Biotech Radar."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

SUPPORTED_SOURCES: Tuple[str, ...] = ("clinicaltrials_gov", "openfda_drugsfda")
SUPPORTED_PHASES: Tuple[str, ...] = (
    "EARLY_PHASE1",
    "PHASE1",
    "PHASE2",
    "PHASE3",
    "PHASE4",
)
SUPPORTED_STATUSES: Tuple[str, ...] = (
    "RECRUITING",
    "ACTIVE_NOT_RECRUITING",
    "NOT_YET_RECRUITING",
    "ENROLLING_BY_INVITATION",
    "COMPLETED",
    "SUSPENDED",
    "TERMINATED",
    "WITHDRAWN",
    "UNKNOWN",
)
DEFAULT_STATUSES: Tuple[str, ...] = ("RECRUITING", "ACTIVE_NOT_RECRUITING")
SUPPORTED_SPONSOR_CLASSES: Tuple[str, ...] = (
    "INDUSTRY",
    "NIH",
    "FED",
    "NETWORK",
    "OTHER",
    "OTHER_GOV",
    "INDIV",
    "AMBIG",
)

SOURCE_LABELS: Dict[str, str] = {
    "clinicaltrials_gov": "ClinicalTrials.gov API v2",
    "openfda_drugsfda": "OpenFDA Drugs@FDA API",
}

_NCT_ID_RE = re.compile(r"^NCT\d{8}$", re.IGNORECASE)

_PHASE_ALIAS_MAP: Dict[str, Tuple[str, ...]] = {
    "EARLY_PHASE1": ("EARLY_PHASE1",),
    "EARLYPHASE1": ("EARLY_PHASE1",),
    "PHASE0": ("EARLY_PHASE1",),
    "0": ("EARLY_PHASE1",),
    "PHASE1": ("PHASE1",),
    "PHASEI": ("PHASE1",),
    "1": ("PHASE1",),
    "I": ("PHASE1",),
    "PHASE2": ("PHASE2",),
    "PHASEII": ("PHASE2",),
    "2": ("PHASE2",),
    "II": ("PHASE2",),
    "PHASE3": ("PHASE3",),
    "PHASEIII": ("PHASE3",),
    "3": ("PHASE3",),
    "III": ("PHASE3",),
    "PHASE4": ("PHASE4",),
    "PHASEIV": ("PHASE4",),
    "4": ("PHASE4",),
    "IV": ("PHASE4",),
    "PHASE1/2": ("PHASE1", "PHASE2"),
    "PHASE1/PHASE2": ("PHASE1", "PHASE2"),
    "1/2": ("PHASE1", "PHASE2"),
    "PHASE2/3": ("PHASE2", "PHASE3"),
    "PHASE2/PHASE3": ("PHASE2", "PHASE3"),
    "2/3": ("PHASE2", "PHASE3"),
}


def _clean_string_list(value: Any) -> Tuple[str, ...]:
    """Normalize a list or comma-separated string into unique stripped strings."""
    if value is None:
        return ()
    items: Iterable[Any]
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        items = value
    else:
        return ()
    seen = set()
    cleaned: List[str] = []
    for raw in items:
        text = str(raw).strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return tuple(cleaned)


def normalize_nct_ids(value: Any) -> Tuple[str, ...]:
    raw_items = _clean_string_list(value)
    out: List[str] = []
    seen = set()
    for item in raw_items:
        norm = item.upper()
        if _NCT_ID_RE.match(norm) and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return tuple(out)


def normalize_phases(value: Any) -> Tuple[str, ...]:
    raw_items = _clean_string_list(value)
    out: List[str] = []
    seen = set()
    for item in raw_items:
        token = re.sub(r"[\s_\-]+", "", item.upper())
        mapped = _PHASE_ALIAS_MAP.get(token)
        if mapped is None:
            upper_norm = item.strip().upper().replace(" ", "_")
            mapped = (upper_norm,) if upper_norm in SUPPORTED_PHASES else ()
        for ph in mapped:
            if ph not in seen:
                seen.add(ph)
                out.append(ph)
    return tuple(out)


def normalize_statuses(value: Any, *, allow_empty: bool = False) -> Tuple[str, ...]:
    raw_items = _clean_string_list(value)
    out: List[str] = []
    seen = set()
    for item in raw_items:
        norm = item.strip().upper().replace(" ", "_").replace("-", "_")
        if norm in SUPPORTED_STATUSES and norm not in seen:
            seen.add(norm)
            out.append(norm)
    if not out and not allow_empty:
        return DEFAULT_STATUSES
    return tuple(out)


def normalize_sponsor_classes(value: Any) -> Tuple[str, ...]:
    raw_items = _clean_string_list(value)
    out: List[str] = []
    seen = set()
    for item in raw_items:
        norm = item.strip().upper().replace(" ", "_").replace("-", "_")
        if norm == "ACADEMIC":
            norm = "OTHER"
        if norm in SUPPORTED_SPONSOR_CLASSES and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return tuple(out)


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _parse_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y", "on"):
        return True
    if text in ("0", "false", "no", "n", "off"):
        return False
    return default


def parse_optional_budget_usd(value: Any) -> Optional[float]:
    """Parse an optional budget limit in USD safely.

    Returns ``None`` when unlimited, empty, non-finite (e.g. ``float('inf')``
    from Apify Unlimited budget runs), or non-positive.
    """
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed) or parsed <= 0.0:
        return None
    return parsed


@dataclass(frozen=True)
class RadarConfig:
    """Normalized execution configuration for ClinicalTrials.gov v2 + OpenFDA Biotech Radar."""

    condition: str = ""
    conditions: Tuple[str, ...] = ()
    intervention: str = ""
    interventions: Tuple[str, ...] = ()
    query: str = ""
    nct_ids: Tuple[str, ...] = ()
    phases: Tuple[str, ...] = ()
    statuses: Tuple[str, ...] = DEFAULT_STATUSES
    sponsor_classes: Tuple[str, ...] = ()
    sponsors: Tuple[str, ...] = ()
    lookback_days: int = 90
    sources: Tuple[str, ...] = SUPPORTED_SOURCES
    enrich_openfda: bool = True
    max_pages: int = 2
    page_size: int = 25
    max_fda_enrichments: int = 8
    max_output_items: int = 25
    openfda_api_key: str = ""
    max_budget_usd: Optional[float] = None
    timeout_seconds: float = 20.0

    @property
    def all_conditions(self) -> Tuple[str, ...]:
        combined = []
        seen = set()
        for item in (self.condition, *self.conditions):
            cleaned = item.strip()
            if cleaned and cleaned.lower() not in seen:
                seen.add(cleaned.lower())
                combined.append(cleaned)
        return tuple(combined)

    @property
    def all_interventions(self) -> Tuple[str, ...]:
        combined = []
        seen = set()
        for item in (self.intervention, *self.interventions):
            cleaned = item.strip()
            if cleaned and cleaned.lower() not in seen:
                seen.add(cleaned.lower())
                combined.append(cleaned)
        return tuple(combined)

    @classmethod
    def from_input(
        cls,
        raw: Optional[Mapping[str, Any]] = None,
        *,
        env_max_charge_usd: Optional[str] = None,
        env_openfda_api_key: Optional[str] = None,
    ) -> "RadarConfig":
        data: Mapping[str, Any] = raw or {}

        condition = str(data.get("condition") or "").strip()
        conditions = _clean_string_list(data.get("conditions"))
        intervention = str(data.get("intervention") or "").strip()
        interventions = _clean_string_list(data.get("interventions"))
        query = str(data.get("query") or "").strip()
        nct_ids = normalize_nct_ids(data.get("nctIds") or data.get("nct_ids"))
        phases = normalize_phases(data.get("phases"))

        raw_statuses = data.get("statuses")
        if raw_statuses is None:
            statuses = DEFAULT_STATUSES
        elif isinstance(raw_statuses, (list, tuple)) and len(raw_statuses) == 0:
            statuses = ()
        elif isinstance(raw_statuses, str) and raw_statuses.strip() == "":
            statuses = ()
        else:
            statuses = normalize_statuses(raw_statuses, allow_empty=False)

        sponsor_classes = normalize_sponsor_classes(
            data.get("sponsorClasses")
            or data.get("sponsor_classes")
            or data.get("sponsorType")
            or data.get("sponsor_type")
        )
        sponsors = _clean_string_list(data.get("sponsors"))

        raw_lookback = data.get("lookbackDays", data.get("lookback_days", 90))
        lookback_days = _clamp_int(raw_lookback, 90, 0, 3650)

        raw_sources = _clean_string_list(data.get("sources"))
        sources = tuple(
            s.lower() for s in raw_sources if s.lower() in SUPPORTED_SOURCES
        ) or SUPPORTED_SOURCES

        enrich_openfda = _parse_bool(
            data.get("enrichOpenFda", data.get("enrich_openfda", True)),
            True,
        )
        if "openfda_drugsfda" not in sources:
            enrich_openfda = False

        max_pages = _clamp_int(
            data.get("maxPages", data.get("max_pages", 2)), 2, 1, 5
        )
        page_size = _clamp_int(
            data.get("pageSize", data.get("page_size", 25)), 25, 5, 50
        )
        max_fda_enrichments = _clamp_int(
            data.get("maxFdaEnrichments", data.get("max_fda_enrichments", 8)), 8, 0, 20
        )
        max_output_items = _clamp_int(
            data.get("maxOutputItems", data.get("max_output_items", 25)), 25, 1, 200
        )

        openfda_api_key = str(
            data.get("openfdaApiKey")
            or data.get("openfda_api_key")
            or env_openfda_api_key
            or ""
        ).strip()

        raw_cents = data.get("maxBudgetCents", data.get("max_budget_cents"))
        budget_from_cents: Optional[float] = None
        if raw_cents not in (None, ""):
            try:
                cents_val = float(raw_cents)
                if math.isfinite(cents_val) and cents_val > 0:
                    budget_from_cents = round(cents_val / 100.0, 6)
            except (TypeError, ValueError):
                budget_from_cents = None

        explicit_budget = parse_optional_budget_usd(
            data.get("maxBudgetUsd", data.get("max_budget_usd"))
        )
        env_budget = parse_optional_budget_usd(env_max_charge_usd)

        candidates = [
            b for b in (explicit_budget, budget_from_cents, env_budget) if b is not None
        ]
        max_budget_usd = min(candidates) if candidates else None

        timeout_raw = data.get("timeoutSeconds", data.get("timeout_seconds", 20.0))
        try:
            timeout_seconds = float(timeout_raw)
            if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
                timeout_seconds = 20.0
        except (TypeError, ValueError):
            timeout_seconds = 20.0
        timeout_seconds = max(3.0, min(60.0, timeout_seconds))

        return cls(
            condition=condition,
            conditions=conditions,
            intervention=intervention,
            interventions=interventions,
            query=query,
            nct_ids=nct_ids,
            phases=phases,
            statuses=statuses,
            sponsor_classes=sponsor_classes,
            sponsors=sponsors,
            lookback_days=lookback_days,
            sources=sources,
            enrich_openfda=enrich_openfda,
            max_pages=max_pages,
            page_size=page_size,
            max_fda_enrichments=max_fda_enrichments,
            max_output_items=max_output_items,
            openfda_api_key=openfda_api_key,
            max_budget_usd=max_budget_usd,
            timeout_seconds=timeout_seconds,
        )


@dataclass
class FdaApplicationSummary:
    """Enterprise-level OpenFDA Drugs@FDA regulatory record (Zero-PII)."""

    application_number: str
    sponsor_name: str
    brand_names: List[str] = field(default_factory=list)
    active_ingredients: List[str] = field(default_factory=list)
    dosage_forms: List[str] = field(default_factory=list)
    routes: List[str] = field(default_factory=list)
    pharm_class_epc: List[str] = field(default_factory=list)
    latest_submission_type: str = ""
    latest_submission_status: str = ""
    latest_submission_date: Optional[str] = None
    review_priority: str = ""
    submission_class_desc: str = ""
    fda_url: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ClinicalTrialRecord:
    """Normalized clinical trial & milestone record (strictly Zero-PII)."""

    nct_id: str
    brief_title: str
    official_title: str = ""
    acronym: str = ""
    overall_status: str = "UNKNOWN"
    last_known_status: str = ""
    study_type: str = "INTERVENTIONAL"
    phases: List[str] = field(default_factory=list)
    conditions: List[str] = field(default_factory=list)
    interventions: List[Dict[str, str]] = field(default_factory=list)
    intervention_names: List[str] = field(default_factory=list)
    lead_sponsor_name: str = ""
    lead_sponsor_class: str = "OTHER"
    collaborators: List[Dict[str, str]] = field(default_factory=list)
    enrollment_count: Optional[int] = None
    enrollment_type: str = ""
    primary_purpose: str = ""
    allocation: str = ""
    masking: str = ""
    is_fda_regulated_drug: Optional[bool] = None
    has_dmc: Optional[bool] = None
    brief_summary: str = ""
    primary_outcomes: List[Dict[str, str]] = field(default_factory=list)
    secondary_outcomes_count: int = 0
    start_date: Optional[str] = None
    start_date_type: str = ""
    primary_completion_date: Optional[str] = None
    primary_completion_date_type: str = ""
    completion_date: Optional[str] = None
    completion_date_type: str = ""
    study_first_post_date: Optional[str] = None
    last_update_post_date: Optional[str] = None
    days_to_primary_completion: Optional[int] = None
    days_since_last_update: Optional[int] = None
    milestone_stage: str = "ACTIVE_ENROLLING"
    location_countries: List[str] = field(default_factory=list)
    location_count: int = 0
    fda_approved_match: bool = False
    fda_regulatory_status: str = "NOT_CHECKED"
    fda_applications: List[Dict[str, Any]] = field(default_factory=list)
    commercial_urgency_score: float = 0.0
    competitive_density_score: float = 0.0
    composite_signal_score: float = 0.0
    commercial_priority_tier: str = "P3_EARLY_DISCOVERY"
    competitive_density_tier: str = "WHITE_SPACE_EMERGING"
    score_breakdown: Dict[str, float] = field(default_factory=dict)
    trial_url: str = ""
    sources: List[str] = field(default_factory=lambda: ["clinicaltrials_gov"])

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SourceExecutionStat:
    source: str
    source_name: str
    status: str  # ok | partial | error | skipped | budget_stopped
    requests_made: int = 0
    raw_records_scanned: int = 0
    matched_records: int = 0
    duration_ms: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RadarRunResult:
    run_timestamp: str
    query_summary: Dict[str, Any]
    total_available_api: Optional[int]
    total_scanned: int
    total_matched_before_limit: int
    duplicates_removed: int
    total_returned: int
    budget_stopped: bool
    landscape_summary: Dict[str, Any]
    source_stats: List[SourceExecutionStat]
    billing: Dict[str, Any]
    trials: List[ClinicalTrialRecord]
    fda_drugs: List[FdaApplicationSummary]
    markdown_brief: str

    def to_summary_dict(self) -> Dict[str, Any]:
        return {
            "run_timestamp": self.run_timestamp,
            "query_summary": self.query_summary,
            "total_available_api": self.total_available_api,
            "total_scanned": self.total_scanned,
            "total_matched_before_limit": self.total_matched_before_limit,
            "duplicates_removed": self.duplicates_removed,
            "total_returned": self.total_returned,
            "budget_stopped": self.budget_stopped,
            "landscape_summary": self.landscape_summary,
            "source_stats": [s.to_dict() for s in self.source_stats],
            "billing": self.billing,
            "trials": [t.to_dict() for t in self.trials],
            "fda_drugs": [d.to_dict() for d in self.fda_drugs],
        }
