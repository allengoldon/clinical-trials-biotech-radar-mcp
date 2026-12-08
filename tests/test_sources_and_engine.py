"""Offline unit tests for ClinicalTrials.gov v2 + OpenFDA parsers, Zero-PII, scoring, and engine."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.engine import RadarEngine
from src.fetcher import HttpNotFoundError
from src.models import RadarConfig
from src.sources import build_clinicaltrials_search_url, parse_clinicaltrials_study


def _sample_ct_studies() -> Dict[str, Any]:
    return {
        "totalCount": 2,
        "studies": [
            {
                "protocolSection": {
                    "identificationModule": {
                        "nctId": "NCT05550001",
                        "briefTitle": "Phase 3 Study of Pembrolizumab + Novel ADC in NSCLC",
                        "officialTitle": "Randomized Phase 3 Trial of Pembrolizumab Plus ADC in Stage III NSCLC",
                        "acronym": "KEY-ADC-3",
                    },
                    "statusModule": {
                        "overallStatus": "ACTIVE_NOT_RECRUITING",
                        "startDateStruct": {"date": "2024-02-01", "type": "ACTUAL"},
                        "primaryCompletionDateStruct": {
                            "date": "2027-02-15",
                            "type": "ESTIMATED",
                        },
                        "completionDateStruct": {"date": "2028-06-30", "type": "ESTIMATED"},
                        "studyFirstPostDateStruct": {"date": "2024-01-20", "type": "ACTUAL"},
                        "lastUpdatePostDateStruct": {"date": "2026-12-01", "type": "ACTUAL"},
                    },
                    "sponsorCollaboratorsModule": {
                        "responsibleParty": {
                            "type": "PRINCIPAL_INVESTIGATOR",
                            "investigatorFullName": "Dr. Jane Secret Investigator, MD",
                            "investigatorTitle": "Chief Investigator",
                        },
                        "leadSponsor": {
                            "name": "Merck Sharp & Dohme LLC",
                            "class": "INDUSTRY",
                        },
                        "collaborators": [
                            {"name": "Daiichi Sankyo", "class": "INDUSTRY"}
                        ],
                    },
                    "oversightModule": {
                        "isFdaRegulatedDrug": True,
                        "oversightHasDmc": True,
                    },
                    "descriptionModule": {
                        "briefSummary": (
                            "Evaluates PFS and OS. Contact trial desk at pi-secret@example.org "
                            "or +1-617-555-0199 for site registry details."
                        )
                    },
                    "conditionsModule": {"conditions": ["Non-Small Cell Lung Cancer"]},
                    "designModule": {
                        "studyType": "INTERVENTIONAL",
                        "phases": ["PHASE3"],
                        "designInfo": {
                            "allocation": "RANDOMIZED",
                            "interventionModel": "PARALLEL",
                            "primaryPurpose": "TREATMENT",
                            "maskingInfo": {"masking": "DOUBLE"},
                        },
                        "enrollmentInfo": {"count": 640, "type": "ESTIMATED"},
                    },
                    "armsInterventionsModule": {
                        "interventions": [
                            {"type": "BIOLOGICAL", "name": "Pembrolizumab"},
                            {"type": "DRUG", "name": "Novel-ADC-101"},
                            {"type": "OTHER", "name": "Placebo"},
                        ]
                    },
                    "outcomesModule": {
                        "primaryOutcomes": [
                            {
                                "measure": "Progression-Free Survival (PFS) by BICR",
                                "timeFrame": "Up to 36 months",
                            }
                        ],
                        "secondaryOutcomes": [{"measure": "Overall Survival"}],
                    },
                    "contactsLocationsModule": {
                        "centralContacts": [
                            {
                                "name": "Coordinator Bob Hidden",
                                "email": "bob.hidden@example.com",
                                "phone": "555-010-9999",
                            }
                        ],
                        "overallOfficials": [
                            {"name": "Prof. Alice Private", "role": "STUDY_CHAIR"}
                        ],
                        "locations": [
                            {
                                "facility": "Boston Cancer Center",
                                "country": "United States",
                                "contacts": [{"name": "Site Nurse Private"}],
                            },
                            {
                                "facility": "Berlin Charite",
                                "country": "Germany",
                            },
                        ],
                    },
                }
            },
            {
                "protocolSection": {
                    "identificationModule": {
                        "nctId": "NCT05550002",
                        "briefTitle": "Phase 1 NIH Exploratory Biomarker Trial in NSCLC",
                        "officialTitle": "Phase 1 Open-Label Trial of Biomarker-Guided Therapy in NSCLC",
                    },
                    "statusModule": {
                        "overallStatus": "RECRUITING",
                        "startDateStruct": {"date": "2025-05-01", "type": "ACTUAL"},
                        "primaryCompletionDateStruct": {
                            "date": "2028-05-01",
                            "type": "ESTIMATED",
                        },
                        "lastUpdatePostDateStruct": {"date": "2026-10-15", "type": "ACTUAL"},
                    },
                    "sponsorCollaboratorsModule": {
                        "leadSponsor": {
                            "name": "National Cancer Institute (NCI)",
                            "class": "NIH",
                        }
                    },
                    "oversightModule": {"isFdaRegulatedDrug": False},
                    "conditionsModule": {"conditions": ["Non-Small Cell Lung Cancer"]},
                    "designModule": {
                        "studyType": "INTERVENTIONAL",
                        "phases": ["PHASE1"],
                        "enrollmentInfo": {"count": 40, "type": "ESTIMATED"},
                    },
                    "armsInterventionsModule": {
                        "interventions": [{"type": "DRUG", "name": "Investigational-X"}]
                    },
                    "contactsLocationsModule": {
                        "locations": [{"country": "United States"}]
                    },
                }
            },
        ],
    }


def _sample_fda_pembrolizumab() -> Dict[str, Any]:
    return {
        "meta": {"results": {"total": 1}},
        "results": [
            {
                "application_number": "BLA125514",
                "sponsor_name": "MERCK SHARP DOHME",
                "products": [
                    {
                        "brand_name": "KEYTRUDA",
                        "dosage_form": "INJECTION",
                        "route": "INTRAVENOUS",
                        "active_ingredients": [{"name": "PEMBROLIZUMAB"}],
                    }
                ],
                "openfda": {
                    "pharm_class_epc": ["Programmed Death Receptor-1 Blocking Antibody [EPC]"]
                },
                "submissions": [
                    {
                        "submission_type": "SUPPL",
                        "submission_number": "155",
                        "submission_status": "AP",
                        "submission_status_date": "20260815",
                        "review_priority": "PRIORITY",
                        "submission_class_code_description": "Efficacy",
                    }
                ],
            }
        ],
    }


class _StubFetcher:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def get_json(
        self, url: str, extra_headers: Optional[Mapping[str, str]] = None
    ) -> Any:
        self.urls.append(url)
        if "clinicaltrials.gov/api/v2/studies/NCT05550001" in url:
            return _sample_ct_studies()["studies"][0]
        if "clinicaltrials.gov/api/v2/studies" in url:
            return _sample_ct_studies()
        if "api.fda.gov/drug/drugsfda.json" in url:
            if "PEMBROLIZUMAB" in url.upper():
                return _sample_fda_pembrolizumab()
            raise HttpNotFoundError("HTTP 404 Not Found")
        raise AssertionError(f"Unexpected URL: {url}")


class TestSourcesAndEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)
        self.fetcher = _StubFetcher()
        self.engine = RadarEngine(
            fetcher=self.fetcher,
            now_provider=lambda: self.now,
            sleep_fn=lambda _: None,
        )

    def test_zero_pii_excludes_investigators_contacts_and_scrubs_inline_pii(self) -> None:
        study = _sample_ct_studies()["studies"][0]
        rec = parse_clinicaltrials_study(study)
        self.assertIsNotNone(rec)
        assert rec is not None
        serialized = json.dumps(rec.to_dict())

        for forbidden in (
            "Jane Secret Investigator",
            "Bob Hidden",
            "Alice Private",
            "Site Nurse Private",
            "pi-secret@example.org",
            "bob.hidden@example.com",
            "617-555-0199",
            "555-010-9999",
        ):
            self.assertNotIn(forbidden, serialized)

        self.assertIn("[REDACTED_EMAIL]", rec.brief_summary)
        self.assertIn("[REDACTED_PHONE]", rec.brief_summary)
        self.assertEqual(rec.lead_sponsor_name, "Merck Sharp & Dohme LLC")
        self.assertEqual(rec.location_countries, ["United States", "Germany"])
        self.assertEqual(rec.location_count, 2)

    def test_phase_normalization_and_search_url_builder(self) -> None:
        cfg = RadarConfig.from_input(
            {
                "condition": "non-small cell lung cancer",
                "intervention": "pembrolizumab",
                "phases": ["Phase 3", "2"],
                "statuses": ["RECRUITING", "ACTIVE_NOT_RECRUITING"],
                "sponsorClasses": ["INDUSTRY", "NIH"],
                "lookbackDays": 60,
            }
        )
        self.assertEqual(cfg.phases, ("PHASE3", "PHASE2"))
        self.assertEqual(cfg.sponsor_classes, ("INDUSTRY", "NIH"))
        url = build_clinicaltrials_search_url(cfg, self.now)
        self.assertIn("query.cond=non-small+cell+lung+cancer", url)
        self.assertIn("query.intr=pembrolizumab", url)
        self.assertIn("filter.overallStatus=RECRUITING%2CACTIVE_NOT_RECRUITING", url)
        self.assertIn("AREA%5BPhase%5DPHASE3", url)
        self.assertIn("AREA%5BLeadSponsorClass%5DINDUSTRY", url)
        self.assertIn("AREA%5BLastUpdatePostDate%5DRANGE%5B2026-10-09%2CMAX%5D", url)

    def test_end_to_end_scoring_openfda_correlation_and_brief_cta(self) -> None:
        cfg = RadarConfig.from_input(
            {
                "condition": "non-small cell lung cancer",
                "lookbackDays": 90,
                "maxPages": 1,
                "maxFdaEnrichments": 5,
            }
        )
        res = self.engine.run(cfg)
        self.assertEqual(res.total_scanned, 2)
        self.assertEqual(res.total_returned, 2)
        self.assertFalse(res.budget_stopped)

        # Phase 3 Industry + FDA match + 69d readout should rank #1 with P0_IMMINENT_CATALYST
        top = res.trials[0]
        second = res.trials[1]
        self.assertEqual(top.nct_id, "NCT05550001")
        self.assertEqual(top.commercial_priority_tier, "P0_IMMINENT_CATALYST")
        self.assertEqual(top.milestone_stage, "IMMINENT_READOUT_90D")
        self.assertTrue(top.fda_approved_match)
        self.assertEqual(top.fda_applications[0]["application_number"], "BLA125514")
        self.assertGreater(top.commercial_urgency_score, second.commercial_urgency_score)
        self.assertGreaterEqual(top.commercial_urgency_score, 85.0)
        self.assertGreater(top.competitive_density_score, 0.0)

        # Placebo must NOT be queried against OpenFDA
        fda_calls = [u for u in self.fetcher.urls if "api.fda.gov" in u]
        self.assertFalse(any("Placebo" in u for u in fda_calls))

        # Check PPE billing: start ($0.005) + 1 ct ($0.010) + 3 fda ($0.024) + 2 trials ($0.004) = $0.043
        self.assertEqual(res.billing["total_micro_usd"], 43_000)

        # Brief contains required sections and CTA links
        self.assertIn("CLINICAL_TRIALS_BRIEF.md", res.markdown_brief)
        self.assertIn("NCT05550001", res.markdown_brief)
        self.assertIn("BLA125514", res.markdown_brief)
        self.assertIn("https://apify.com/devpulse_labs", res.markdown_brief)
        self.assertIn("MCP Production Starter Kit ($29/$49)", res.markdown_brief)


if __name__ == "__main__":
    unittest.main()
