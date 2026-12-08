"""Official ClinicalTrials.gov v2 & OpenFDA Drugs@FDA API adapters, Zero-PII parsers, and filters."""

from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from src.fetcher import HttpNotFoundError, SafeHttpFetcher
from src.models import (
    ClinicalTrialRecord,
    FdaApplicationSummary,
    RadarConfig,
)

CLINICALTRIALS_STUDIES_URL: str = "https://clinicaltrials.gov/api/v2/studies"
OPENFDA_DRUGSFDA_URL: str = "https://api.fda.gov/drug/drugsfda.json"

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{3}\)?[\s.\-]?)\d{3}[\s.\-]?\d{4}(?!\d)"
)
_GENERIC_DRUG_STOPWORDS = frozenset(
    {
        "placebo",
        "standard of care",
        "soc",
        "saline",
        "sham",
        "no intervention",
        "observation",
        "best supportive care",
        "chemotherapy",
        "radiation therapy",
        "radiotherapy",
        "surgery",
        "dietary supplement",
        "vehicle",
        "normal saline",
        "matching placebo",
    }
)


def scrub_pii_text(text: str, max_len: int = 1200) -> str:
    """Remove accidental emails or phone numbers from public trial text fields."""
    if not text:
        return ""
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", str(text))
    cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3].rstrip() + "..."
    return cleaned


def parse_date_utc(raw: Optional[str]) -> Optional[datetime]:
    """Parse YYYY-MM-DD, YYYY-MM, YYYYMMDD, or ISO-8601 into UTC datetime."""
    if not raw:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    for fmt, length in (
        ("%Y-%m-%d", 10),
        ("%Y%m%d", 8),
        ("%Y-%m", 7),
        ("%Y", 4),
    ):
        if len(text) >= length:
            try:
                dt = datetime.strptime(text[:length], fmt)
                return dt.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
    return None


def format_utc_iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _format_yyyymmdd_iso(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    text = str(raw).strip()
    if len(text) == 8 and text.isdigit():
        return f"{text[0:4]}-{text[4:6]}-{text[6:8]}"
    return text


def _dedup_list(items: Iterable[str], limit: int = 15) -> List[str]:
    out: List[str] = []
    seen = set()
    for item in items:
        text = str(item).strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            out.append(text)
            if len(out) >= limit:
                break
    return out


def _trial_url(nct_id: str) -> str:
    return f"https://clinicaltrials.gov/study/{urllib.parse.quote(nct_id)}"


def _fda_app_url(app_no: str) -> str:
    digits = re.sub(r"\D+", "", app_no or "")
    if not digits:
        return "https://www.accessdata.fda.gov/scripts/cder/daf/"
    return f"https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo={digits}"


def _clean_drug_candidate_name(name: str) -> str:
    """Normalize intervention name to a core active substance/drug token for OpenFDA."""
    cleaned = re.sub(r"\([^)]*\)", " ", str(name or ""))
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|ml|iu|%)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;:-")
    return cleaned


def is_queryable_drug_term(name: str) -> bool:
    cleaned = _clean_drug_candidate_name(name).lower()
    if len(cleaned) < 3 or cleaned in _GENERIC_DRUG_STOPWORDS:
        return False
    if any(sw in cleaned for sw in ("placebo", "saline", "standard of care", "sham")):
        return False
    return True


def parse_clinicaltrials_study(study: Mapping[str, Any]) -> Optional[ClinicalTrialRecord]:
    """Parse a single ClinicalTrials.gov v2 study JSON strictly without personal PII."""
    if not isinstance(study, Mapping):
        return None
    proto = study.get("protocolSection")
    if not isinstance(proto, Mapping):
        return None

    ident = proto.get("identificationModule")
    if not isinstance(ident, Mapping):
        return None
    nct_id = str(ident.get("nctId") or "").strip().upper()
    if not nct_id:
        return None

    brief_title = scrub_pii_text(str(ident.get("briefTitle") or "").strip(), max_len=400)
    official_title = scrub_pii_text(str(ident.get("officialTitle") or "").strip(), max_len=600)
    acronym = str(ident.get("acronym") or "").strip()

    status_mod = proto.get("statusModule")
    status_mod = status_mod if isinstance(status_mod, Mapping) else {}
    overall_status = str(status_mod.get("overallStatus") or "UNKNOWN").strip().upper()
    last_known_status = str(status_mod.get("lastKnownStatus") or "").strip().upper()

    def _struct_date(key: str) -> Tuple[Optional[str], str]:
        block = status_mod.get(key)
        if isinstance(block, Mapping):
            d = str(block.get("date") or "").strip() or None
            t = str(block.get("type") or "").strip().upper()
            return d, t
        return None, ""

    start_date, start_date_type = _struct_date("startDateStruct")
    primary_completion_date, primary_completion_date_type = _struct_date(
        "primaryCompletionDateStruct"
    )
    completion_date, completion_date_type = _struct_date("completionDateStruct")
    study_first_post_date, _ = _struct_date("studyFirstPostDateStruct")
    last_update_post_date, _ = _struct_date("lastUpdatePostDateStruct")

    # Zero-PII: read ONLY leadSponsor & collaborators; NEVER read responsibleParty!
    spons_mod = proto.get("sponsorCollaboratorsModule")
    spons_mod = spons_mod if isinstance(spons_mod, Mapping) else {}
    lead_sponsor = spons_mod.get("leadSponsor")
    lead_sponsor = lead_sponsor if isinstance(lead_sponsor, Mapping) else {}
    lead_sponsor_name = scrub_pii_text(str(lead_sponsor.get("name") or "").strip(), max_len=200)
    lead_sponsor_class = str(lead_sponsor.get("class") or "OTHER").strip().upper()

    collaborators: List[Dict[str, str]] = []
    for collab in spons_mod.get("collaborators") or []:
        if not isinstance(collab, Mapping):
            continue
        cname = scrub_pii_text(str(collab.get("name") or "").strip(), max_len=180)
        cclass = str(collab.get("class") or "OTHER").strip().upper()
        if cname:
            collaborators.append({"name": cname, "class": cclass})
            if len(collaborators) >= 8:
                break

    oversight_mod = proto.get("oversightModule")
    oversight_mod = oversight_mod if isinstance(oversight_mod, Mapping) else {}
    is_fda_reg = oversight_mod.get("isFdaRegulatedDrug")
    has_dmc = oversight_mod.get("oversightHasDmc")

    desc_mod = proto.get("descriptionModule")
    desc_mod = desc_mod if isinstance(desc_mod, Mapping) else {}
    brief_summary = scrub_pii_text(str(desc_mod.get("briefSummary") or "").strip(), max_len=700)

    cond_mod = proto.get("conditionsModule")
    cond_mod = cond_mod if isinstance(cond_mod, Mapping) else {}
    conditions = _dedup_list(
        [str(c) for c in (cond_mod.get("conditions") or []) if str(c).strip()],
        limit=12,
    )

    design_mod = proto.get("designModule")
    design_mod = design_mod if isinstance(design_mod, Mapping) else {}
    study_type = str(design_mod.get("studyType") or "INTERVENTIONAL").strip().upper()
    phases = _dedup_list(
        [str(p).strip().upper() for p in (design_mod.get("phases") or []) if str(p).strip()],
        limit=4,
    )
    design_info = design_mod.get("designInfo")
    design_info = design_info if isinstance(design_info, Mapping) else {}
    primary_purpose = str(design_info.get("primaryPurpose") or "").strip().upper()
    allocation = str(design_info.get("allocation") or "").strip().upper()
    masking_info = design_info.get("maskingInfo")
    masking = (
        str(masking_info.get("masking") or "").strip().upper()
        if isinstance(masking_info, Mapping)
        else ""
    )

    enroll_info = design_mod.get("enrollmentInfo")
    enroll_info = enroll_info if isinstance(enroll_info, Mapping) else {}
    enrollment_count: Optional[int] = None
    if enroll_info.get("count") is not None:
        try:
            enrollment_count = int(enroll_info["count"])
        except (TypeError, ValueError):
            enrollment_count = None
    enrollment_type = str(enroll_info.get("type") or "").strip().upper()

    arms_mod = proto.get("armsInterventionsModule")
    arms_mod = arms_mod if isinstance(arms_mod, Mapping) else {}
    interventions: List[Dict[str, str]] = []
    intervention_names: List[str] = []
    seen_intr = set()
    for intr in arms_mod.get("interventions") or []:
        if not isinstance(intr, Mapping):
            continue
        iname = scrub_pii_text(str(intr.get("name") or "").strip(), max_len=160)
        itype = str(intr.get("type") or "OTHER").strip().upper()
        if not iname:
            continue
        key = (itype, iname.lower())
        if key not in seen_intr:
            seen_intr.add(key)
            interventions.append({"type": itype, "name": iname})
            intervention_names.append(iname)
        if len(interventions) >= 12:
            break
    intervention_names = _dedup_list(intervention_names, limit=12)

    outcomes_mod = proto.get("outcomesModule")
    outcomes_mod = outcomes_mod if isinstance(outcomes_mod, Mapping) else {}
    primary_outcomes: List[Dict[str, str]] = []
    for out_item in outcomes_mod.get("primaryOutcomes") or []:
        if not isinstance(out_item, Mapping):
            continue
        measure = scrub_pii_text(str(out_item.get("measure") or "").strip(), max_len=240)
        timeframe = scrub_pii_text(str(out_item.get("timeFrame") or "").strip(), max_len=120)
        if measure:
            primary_outcomes.append({"measure": measure, "time_frame": timeframe})
            if len(primary_outcomes) >= 5:
                break
    secondary_outcomes_count = len(outcomes_mod.get("secondaryOutcomes") or [])

    # Zero-PII: read ONLY location countries and aggregate count; NEVER read contacts/officials!
    cl_mod = proto.get("contactsLocationsModule")
    cl_mod = cl_mod if isinstance(cl_mod, Mapping) else {}
    locations = cl_mod.get("locations") if isinstance(cl_mod.get("locations"), list) else []
    countries = _dedup_list(
        [
            str(loc.get("country") or "").strip()
            for loc in locations
            if isinstance(loc, Mapping) and str(loc.get("country") or "").strip()
        ],
        limit=25,
    )

    return ClinicalTrialRecord(
        nct_id=nct_id,
        brief_title=brief_title,
        official_title=official_title,
        acronym=acronym,
        overall_status=overall_status,
        last_known_status=last_known_status,
        study_type=study_type,
        phases=phases,
        conditions=conditions,
        interventions=interventions,
        intervention_names=intervention_names,
        lead_sponsor_name=lead_sponsor_name,
        lead_sponsor_class=lead_sponsor_class,
        collaborators=collaborators,
        enrollment_count=enrollment_count,
        enrollment_type=enrollment_type,
        primary_purpose=primary_purpose,
        allocation=allocation,
        masking=masking,
        is_fda_regulated_drug=bool(is_fda_reg) if isinstance(is_fda_reg, bool) else None,
        has_dmc=bool(has_dmc) if isinstance(has_dmc, bool) else None,
        brief_summary=brief_summary,
        primary_outcomes=primary_outcomes,
        secondary_outcomes_count=secondary_outcomes_count,
        start_date=start_date,
        start_date_type=start_date_type,
        primary_completion_date=primary_completion_date,
        primary_completion_date_type=primary_completion_date_type,
        completion_date=completion_date,
        completion_date_type=completion_date_type,
        study_first_post_date=study_first_post_date,
        last_update_post_date=last_update_post_date,
        location_countries=countries,
        location_count=len(locations),
        trial_url=_trial_url(nct_id),
        sources=["clinicaltrials_gov"],
    )


def build_clinicaltrials_search_url(
    config: RadarConfig,
    now: datetime,
    page_token: Optional[str] = None,
) -> str:
    """Build a ClinicalTrials.gov v2 studies query URL from RadarConfig."""
    params: Dict[str, str] = {
        "pageSize": str(config.page_size),
        "countTotal": "true",
        "sort": "LastUpdatePostDate:desc",
        "format": "json",
    }
    if config.all_conditions:
        params["query.cond"] = " OR ".join(config.all_conditions)
    if config.all_interventions:
        params["query.intr"] = " OR ".join(config.all_interventions)
    if config.sponsors:
        params["query.spons"] = " OR ".join(config.sponsors)
    if config.query:
        params["query.term"] = config.query
    if config.statuses:
        params["filter.overallStatus"] = ",".join(config.statuses)

    advanced_clauses: List[str] = []
    if config.phases:
        phase_expr = " OR ".join(f"AREA[Phase]{p}" for p in config.phases)
        advanced_clauses.append(f"({phase_expr})" if len(config.phases) > 1 else phase_expr)
    if config.sponsor_classes:
        spons_expr = " OR ".join(
            f"AREA[LeadSponsorClass]{sc}" for sc in config.sponsor_classes
        )
        advanced_clauses.append(
            f"({spons_expr})" if len(config.sponsor_classes) > 1 else spons_expr
        )
    if config.lookback_days > 0:
        since = (now - timedelta(days=config.lookback_days)).strftime("%Y-%m-%d")
        advanced_clauses.append(f"AREA[LastUpdatePostDate]RANGE[{since},MAX]")

    if advanced_clauses:
        params["filter.advanced"] = " AND ".join(advanced_clauses)

    if page_token:
        params["pageToken"] = page_token

    return f"{CLINICALTRIALS_STUDIES_URL}?{urllib.parse.urlencode(params)}"


def fetch_clinicaltrials_by_nct(
    fetcher: SafeHttpFetcher,
    nct_id: str,
) -> Optional[ClinicalTrialRecord]:
    """Fetch a single exact NCT study record from ClinicalTrials.gov v2."""
    clean_id = nct_id.strip().upper()
    url = f"{CLINICALTRIALS_STUDIES_URL}/{urllib.parse.quote(clean_id)}?format=json"
    try:
        payload = fetcher.get_json(url)
    except HttpNotFoundError:
        return None
    if not isinstance(payload, Mapping):
        return None
    return parse_clinicaltrials_study(payload)


def fetch_clinicaltrials_pages(
    fetcher: SafeHttpFetcher,
    config: RadarConfig,
    now: datetime,
    can_query_callback: Callable[[], bool],
    on_query_charged: Callable[[], None],
) -> Tuple[List[ClinicalTrialRecord], Optional[int], int]:
    """Paginate ClinicalTrials.gov v2 search results with PPE budget control."""
    records: List[ClinicalTrialRecord] = []
    total_available: Optional[int] = None
    pages_fetched = 0
    page_token: Optional[str] = None

    for _page in range(config.max_pages):
        if not can_query_callback():
            break
        url = build_clinicaltrials_search_url(config, now, page_token=page_token)
        on_query_charged()
        pages_fetched += 1

        payload = fetcher.get_json(url)
        if not isinstance(payload, Mapping):
            break
        if total_available is None and payload.get("totalCount") is not None:
            try:
                total_available = int(payload["totalCount"])
            except (TypeError, ValueError):
                total_available = None

        studies_raw = payload.get("studies")
        if not isinstance(studies_raw, list) or not studies_raw:
            break

        for study in studies_raw:
            rec = parse_clinicaltrials_study(study)
            if rec is not None:
                records.append(rec)

        next_token = payload.get("nextPageToken")
        if not next_token:
            break
        page_token = str(next_token)

    return records, total_available, pages_fetched


def parse_openfda_drug_record(item: Mapping[str, Any]) -> Optional[FdaApplicationSummary]:
    """Parse a single OpenFDA Drugs@FDA application record (Zero-PII)."""
    if not isinstance(item, Mapping):
        return None
    app_no = str(item.get("application_number") or "").strip().upper()
    if not app_no:
        return None
    sponsor_name = scrub_pii_text(str(item.get("sponsor_name") or "").strip(), max_len=160)

    brand_names: List[str] = []
    active_ingredients: List[str] = []
    dosage_forms: List[str] = []
    routes: List[str] = []

    for prod in item.get("products") or []:
        if not isinstance(prod, Mapping):
            continue
        bname = str(prod.get("brand_name") or "").strip()
        if bname:
            brand_names.append(bname)
        dform = str(prod.get("dosage_form") or "").strip()
        if dform:
            dosage_forms.append(dform)
        route = str(prod.get("route") or "").strip()
        if route:
            routes.append(route)
        for ing in prod.get("active_ingredients") or []:
            if isinstance(ing, Mapping):
                iname = str(ing.get("name") or "").strip()
                if iname:
                    active_ingredients.append(iname)

    openfda = item.get("openfda") if isinstance(item.get("openfda"), Mapping) else {}
    for b in openfda.get("brand_name") or []:
        brand_names.append(str(b))
    for g in openfda.get("generic_name") or []:
        active_ingredients.append(str(g))
    pharm_class_epc = _dedup_list(
        [str(x) for x in (openfda.get("pharm_class_epc") or [])],
        limit=6,
    )

    submissions = [s for s in (item.get("submissions") or []) if isinstance(s, Mapping)]
    submissions.sort(
        key=lambda s: str(s.get("submission_status_date") or ""),
        reverse=True,
    )
    latest = submissions[0] if submissions else {}
    latest_type = str(latest.get("submission_type") or "").strip().upper()
    latest_status = str(latest.get("submission_status") or "").strip().upper()
    latest_date = _format_yyyymmdd_iso(latest.get("submission_status_date"))
    review_priority = str(latest.get("review_priority") or "").strip().upper()
    sub_class_desc = str(latest.get("submission_class_code_description") or "").strip()

    return FdaApplicationSummary(
        application_number=app_no,
        sponsor_name=sponsor_name,
        brand_names=_dedup_list(brand_names, limit=6),
        active_ingredients=_dedup_list(active_ingredients, limit=6),
        dosage_forms=_dedup_list(dosage_forms, limit=4),
        routes=_dedup_list(routes, limit=4),
        pharm_class_epc=pharm_class_epc,
        latest_submission_type=latest_type,
        latest_submission_status=latest_status,
        latest_submission_date=latest_date,
        review_priority=review_priority,
        submission_class_desc=sub_class_desc,
        fda_url=_fda_app_url(app_no),
    )


def _escape_openfda_term(term: str) -> str:
    return re.sub(r'["\\]+', " ", str(term or "")).strip()


def build_openfda_search_url(
    drug_term: str,
    *,
    limit: int = 5,
    api_key: str = "",
) -> str:
    clean = _escape_openfda_term(drug_term)
    search_expr = (
        f'products.active_ingredients.name:"{clean}" '
        f'OR products.brand_name:"{clean}" '
        f'OR openfda.generic_name:"{clean}" '
        f'OR openfda.brand_name:"{clean}"'
    )
    params: Dict[str, str] = {
        "search": search_expr,
        "limit": str(max(1, min(20, limit))),
    }
    if api_key:
        params["api_key"] = api_key
    return f"{OPENFDA_DRUGSFDA_URL}?{urllib.parse.urlencode(params)}"


def fetch_openfda_drug_approvals(
    fetcher: SafeHttpFetcher,
    drug_term: str,
    *,
    limit: int = 5,
    api_key: str = "",
) -> List[FdaApplicationSummary]:
    """Query OpenFDA Drugs@FDA for an active ingredient or brand drug name."""
    cleaned = _clean_drug_candidate_name(drug_term)
    if not cleaned:
        return []
    url = build_openfda_search_url(cleaned, limit=limit, api_key=api_key)
    try:
        payload = fetcher.get_json(url)
    except HttpNotFoundError:
        return []
    if not isinstance(payload, Mapping):
        return []
    results_raw = payload.get("results")
    if not isinstance(results_raw, list):
        return []
    out: List[FdaApplicationSummary] = []
    for item in results_raw:
        parsed = parse_openfda_drug_record(item)
        if parsed is not None:
            out.append(parsed)
    return out


def filter_trial_record(
    record: ClinicalTrialRecord,
    config: RadarConfig,
    now: datetime,
) -> bool:
    """Apply deterministic local filtering across phases, statuses, sponsor classes, and update window."""
    if config.nct_ids and record.nct_id not in config.nct_ids:
        return False

    if config.statuses and record.overall_status not in config.statuses:
        return False

    if config.phases:
        rec_phases = {p.upper() for p in record.phases}
        if not rec_phases.intersection(config.phases):
            return False

    if config.sponsor_classes:
        if record.lead_sponsor_class.upper() not in config.sponsor_classes:
            return False

    if config.sponsors:
        haystack = " ".join(
            [record.lead_sponsor_name]
            + [c.get("name", "") for c in record.collaborators]
        ).lower()
        if not any(sp.lower() in haystack for sp in config.sponsors):
            return False

    if config.all_conditions:
        cond_text = " ".join(
            [record.brief_title, record.official_title, *record.conditions]
        ).lower()
        if not any(c.lower() in cond_text for c in config.all_conditions):
            return False

    if config.all_interventions:
        intr_text = " ".join(
            [record.brief_title, record.official_title, *record.intervention_names]
        ).lower()
        if not any(i.lower() in intr_text for i in config.all_interventions):
            return False

    if config.query:
        q = config.query.lower()
        full_text = " ".join(
            [
                record.nct_id,
                record.brief_title,
                record.official_title,
                record.brief_summary,
                record.lead_sponsor_name,
                *record.conditions,
                *record.intervention_names,
            ]
        ).lower()
        if q not in full_text:
            return False

    if config.lookback_days > 0 and not config.nct_ids:
        upd_dt = parse_date_utc(record.last_update_post_date)
        if upd_dt is not None:
            cutoff = now - timedelta(days=config.lookback_days)
            if upd_dt < cutoff:
                return False

    return True


def get_supported_sources_catalog() -> Dict[str, Any]:
    """Return official ClinicalTrials.gov v2 + OpenFDA catalog metadata & DevPulse Labs links."""
    return {
        "sources": [
            {
                "id": "clinicaltrials_gov",
                "name": "ClinicalTrials.gov API v2",
                "endpoint": CLINICALTRIALS_STUDIES_URL,
                "auth_required": False,
                "coverage": (
                    "Global interventional & observational clinical trial registrations, "
                    "recruitment status, Phase 1-4 designs, enrollment scale, primary endpoints, "
                    "and primary completion / update milestones."
                ),
                "license": "U.S. National Library of Medicine / NIH Public Domain Data",
            },
            {
                "id": "openfda_drugsfda",
                "name": "OpenFDA Drugs@FDA API",
                "endpoint": OPENFDA_DRUGSFDA_URL,
                "auth_required": False,
                "optional_api_key": "openfdaApiKey / OPENFDA_API_KEY",
                "coverage": (
                    "Official FDA NDA, BLA, and ANDA drug approvals, sponsor names, active ingredients, "
                    "dosage forms, pharmacologic class (EPC), and priority/standard review milestones."
                ),
                "license": "U.S. FDA Open Data (CC0 / Public Domain)",
            },
        ],
        "compliance_policy": {
            "zero_pii": True,
            "excluded_fields": [
                "protocolSection.sponsorCollaboratorsModule.responsibleParty",
                "protocolSection.contactsLocationsModule.overallOfficials",
                "protocolSection.contactsLocationsModule.centralContacts",
                "protocolSection.contactsLocationsModule.locations[].contacts",
            ],
            "ssrf_allowlist": ["clinicaltrials.gov", "api.fda.gov"],
            "https_only": True,
            "blocks_private_and_metadata_ips": True,
        },
        "ecosystem": {
            "publisher": "DevPulse Labs",
            "apify_store": "https://apify.com/devpulse_labs",
            "starter_kit": {
                "name": "MCP Production Starter Kit ($29/$49)",
                "url": "https://havsoul.gumroad.com/l/mcp-production-starter-kit",
            },
        },
    }
