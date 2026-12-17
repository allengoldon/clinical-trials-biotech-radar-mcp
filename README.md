# ClinicalTrials.gov v2 & OpenFDA Biotech Intelligence Radar MCP

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-allengoldon-clinical-trials-biotech-radar-mcp-b1a9f494/badge.svg)](https://www.tensorblock.co/mcp/servers/github-allengoldon-clinical-trials-biotech-radar-mcp-b1a9f494)

Production Apify Actor, standalone Python CLI, and **Model Context Protocol (MCP)** stdio server for biopharma competitive intelligence, clinical catalyst tracking, and regulatory cross-checking across **ClinicalTrials.gov API v2** and **OpenFDA Drugs@FDA**.

> **Run 24×7 Hosted or Upgrade Your Workflow:**
> - **Run Hosted on Apify Store / Cloud MCP:** [Apify Store (`devpulse_labs/clinical-trials-biotech-radar-mcp`)](https://apify.com/devpulse_labs/clinical-trials-biotech-radar-mcp) · [One-Click Hosted MCP (`mcp.apify.com`)](https://mcp.apify.com/?actors=devpulse_labs/clinical-trials-biotech-radar-mcp) · [GitHub Source](https://github.com/allengoldon/clinical-trials-biotech-radar-mcp)
> - **Build Your Own Hardened Biotech & Regulatory MCP Servers?** → [**MCP Production Starter Kit ($29 Solo / $49 Team)**](https://havsoul.gumroad.com/l/mcp-production-starter-kit)
> - **Get All 10+ Engineering, GEO, DevSecOps & MCP Kits (Save 60%+):** → [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle)
> - **Enforce Automated GitHub CI/CD PR Blocking Gates:** → [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

Built for biotech equity analysts, pharma business development / licensing teams, competitive intelligence groups, and AI agents that need structured trial milestones, commercial urgency scoring, and FDA NDA/BLA linkage without brittle scraping, API keys, or personal investigator PII.

---

## Live Sample Output (Real Engine JSON + `CLINICAL_TRIALS_BRIEF.md`)

Running `clinical-trials-biotech-radar-mcp` correlates ClinicalTrials.gov v2 milestone readouts with OpenFDA Drugs@FDA approvals and deterministic `0–100` urgency scores:

```json
{
  "nct_id": "NCT05812345",
  "brief_title": "Phase 3 Study of Pembrolizumab Combination in Stage IIIB/IV NSCLC",
  "phases": ["PHASE3"],
  "overall_status": "ACTIVE_NOT_RECRUITING",
  "lead_sponsor_name": "Merck Sharp & Dohme LLC",
  "lead_sponsor_class": "INDUSTRY",
  "enrollment_count": 680,
  "primary_completion_date": "2027-02-15",
  "days_to_primary_completion": 62,
  "milestone_stage": "IMMINENT_READOUT_90D",
  "fda_approved_match": true,
  "commercial_urgency_score": 92.5,
  "competitive_density_score": 78.0,
  "commercial_priority_tier": "P0_IMMINENT_CATALYST",
  "trial_url": "https://clinicaltrials.gov/study/NCT05812345"
}
```

Sample `CLINICAL_TRIALS_BRIEF.md` Catalyst Matrix:

| # | Urgency | Competition | Tier | NCT ID | Phase(s) | Status | Lead Sponsor (Class) | Primary Readout (Days) | FDA Match |
| ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | 92.5 | 78.0 | `P0_IMMINENT_CATALYST` | [NCT05812345](https://clinicaltrials.gov/study/NCT05812345) | PHASE3 | ACTIVE_NOT_RECRUITING | Merck Sharp & Dohme LLC (INDUSTRY) | 2027-02-15 (62d) | YES |

---

## Key Capabilities

- **100% Official Free Public JSON APIs (Zero Scraping, Zero Required Keys):**
  - **ClinicalTrials.gov API v2:** `https://clinicaltrials.gov/api/v2/studies` (U.S. NIH / NLM public registry).
  - **OpenFDA Drugs@FDA API:** `https://api.fda.gov/drug/drugsfda.json` (works out of the box without authentication; optionally accepts `openfdaApiKey` / `OPENFDA_API_KEY` for higher rate limits).
- **Precision Biopharma Pipeline Filtering:**
  - Filter by **disease condition** (`condition`, `conditions`), **drug/target/biologic** (`intervention`, `interventions`), **exact NCT IDs** (`nctIds`), **clinical phases** (`EARLY_PHASE1`, `PHASE1`, `PHASE2`, `PHASE3`, `PHASE4`), **recruitment statuses** (`RECRUITING`, `ACTIVE_NOT_RECRUITING`, etc.), **sponsor class** (`INDUSTRY`, `NIH`, `FED`, `NETWORK`), **sponsor organization name**, and **recent update window** (`lookbackDays`).
- **Structured Milestones & OpenFDA Cross-Enrichment:**
  - Extracts `start_date`, `primary_completion_date`, `days_to_primary_completion`, `completion_date`, `last_update_post_date`, `days_since_last_update`, `milestone_stage` (`IMMINENT_READOUT_90D`, `UPCOMING_READOUT_180D`, `MID_TERM_READOUT_12M`, `ACTIVE_ENROLLING`, `COMPLETED_OR_CLOSED`), and correlates interventions against OpenFDA Drugs@FDA NDA/BLA/ANDA approvals and review priority (`PRIORITY` / `STANDARD`).
- **Deterministic 0–100 Commercial Urgency & Competitive Density Scoring:**
  - **Commercial Urgency Score (`0–100`):** Phase & regulatory maturity (up to 30 pts) + Industry sponsor & enrollment scale (up to 25 pts) + Primary readout proximity & update momentum (up to 25 pts) + Active recruitment & FDA regulatory linkage (up to 20 pts), mapped to `P0_IMMINENT_CATALYST`, `P1_HIGH_MOMENTUM`, `P2_PIPELINE_WATCH`, and `P3_EARLY_DISCOVERY`.
  - **Competitive Density Score (`0–100`):** Evaluates condition cohort volume, industry sponsor share, late-stage Phase 2/3/4 density, and FDA-approved incumbent therapies (`HIGH_CROWDED`, `MODERATE_COMPETITION`, `WHITE_SPACE_EMERGING`).
- **Strict Zero-PII Enterprise Governance:**
  - Explicitly excludes `responsibleParty` (investigator full names/titles), `overallOfficials`, `centralContacts`, and `locations[].contacts`. Extracts organization-level `leadSponsor` / `collaborators`, aggregate site/country counts, and scrubs any accidental email or phone patterns from trial summaries.
- **SSRF-Hardened Networking & Exact Micro-USD PPE Ledger:**
  - Strictly enforces HTTPS port `443`, host allowlist (`clinicaltrials.gov`, `api.fda.gov`), blocks IP literals, private/loopback/CGNAT/link-local/IMDS IPs, validates every redirect hop, caps response payloads at 20 MiB, and guards Apify `float('inf')` budgets with `math.isfinite()`.

---

## Pay-Per-Event (PPE) Pricing

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `apify-actor-start` | Charged once when a run initializes | `$0.005` |
| `clinicaltrials-api-query` | Charged per ClinicalTrials.gov v2 search page or targeted NCT lookup | `$0.010` |
| `openfda-drug-queried` | Charged per OpenFDA Drugs@FDA regulatory cross-check query | `$0.008` |
| `clinical-trial-scored` | Charged per scored, milestone-parsed trial emitted | `$0.002` |

Example run (2 ClinicalTrials.gov pages + 4 OpenFDA drug checks + 20 scored trials):
`$0.005 + (2 × $0.010) + (4 × $0.008) + (20 × $0.002) = $0.097`.

---

## Input Configuration

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `condition` | string | `""` | Primary disease or indication (e.g., `non-small cell lung cancer`, `obesity`). |
| `conditions` | stringList | `[]` | Additional condition filters. |
| `intervention` | string | `""` | Drug, biologic, or target name (e.g., `pembrolizumab`, `semaglutide`). |
| `interventions` | stringList | `[]` | Additional intervention/target filters. |
| `query` | string | `""` | Optional free-text search term. |
| `nctIds` | stringList | `[]` | Exact NCT identifiers (e.g., `["NCT04850235"]`). |
| `phases` | stringList | `[]` | Filter by phase: `EARLY_PHASE1`, `PHASE1`, `PHASE2`, `PHASE3`, `PHASE4`. |
| `statuses` | stringList | `["RECRUITING", "ACTIVE_NOT_RECRUITING"]` | Recruitment status filter. |
| `sponsorClasses` | stringList | `[]` | Lead sponsor class (`INDUSTRY`, `NIH`, `FED`, `NETWORK`, `OTHER`). |
| `sponsors` | stringList | `[]` | Sponsor organization substring filter (e.g., `["Eli Lilly", "Merck"]`). |
| `lookbackDays` | integer | `90` | Filter `lastUpdatePostDate` within the last N days (`0` = all dates). |
| `sources` | stringList | `["clinicaltrials_gov", "openfda_drugsfda"]` | Official APIs to query. |
| `enrichOpenFda` | boolean | `true` | Cross-check trial drugs against OpenFDA Drugs@FDA. |
| `maxPages` | integer | `2` | Max ClinicalTrials.gov API pages (`1`–`5`). |
| `pageSize` | integer | `25` | Trials per ClinicalTrials.gov API page (`5`–`50`). |
| `maxFdaEnrichments` | integer | `8` | Max OpenFDA drug lookups (`0`–`20`). |
| `maxOutputItems` | integer | `25` | Max scored trials emitted (`1`–`200`). |
| `openfdaApiKey` | string (secret) | — | Optional OpenFDA API key for higher rate limits (no default). |
| `maxBudgetCents` | integer | `0` | Optional soft budget cap in USD cents (`0` = inherit platform limit). |

---

## Output Artifacts

1. **Dataset (`items`):** Scored clinical trial objects with `commercial_urgency_score`, `competitive_density_score`, `commercial_priority_tier`, `competitive_density_tier`, `nct_id`, `brief_title`, `overall_status`, `phases`, `conditions`, `interventions`, `lead_sponsor_name`, `lead_sponsor_class`, `enrollment_count`, `primary_completion_date`, `days_to_primary_completion`, `milestone_stage`, `fda_approved_match`, `fda_regulatory_status`, `fda_applications`, and `trial_url`.
2. **Key-Value Store `OUTPUT`:** Full JSON summary with `landscape_summary`, `source_stats`, exact micro-USD `billing`, `trials`, and `fda_drugs`.
3. **Key-Value Store `CLINICAL_TRIALS_BRIEF.md`:** Executive Markdown biotech catalyst & competitive landscape brief.

---

## Local CLI Usage

Zero third-party dependencies are required for local CLI or MCP stdio mode (Python 3.9+ stdlib only):

```bash
# Search Phase 3 industry-sponsored NSCLC trials with pembrolizumab
python3 -B -m src.main \
  --condition "non-small cell lung cancer" \
  --intervention "pembrolizumab" \
  --phases "PHASE3" \
  --sponsor-classes "INDUSTRY" \
  --lookback-days 180 \
  --output-json ./out/trials_report.json \
  --output-md ./out/CLINICAL_TRIALS_BRIEF.md

# Look up an exact NCT trial ID and print Markdown brief to stdout
python3 -B -m src.main \
  --nct-ids "NCT04850235" \
  --statuses "" \
  --lookback-days 0 \
  --format markdown
```

---

## MCP Server Integration (JSON-RPC 2.0 over stdio)

Start the MCP stdio server:

```bash
python3 -B -m src.main --mcp
```

Example MCP client configuration (`claude_desktop_config.json` / `.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "clinical-trials-biotech-radar": {
      "command": "python3",
      "args": ["-B", "-m", "src.main", "--mcp"],
      "cwd": "/path/to/clinical-trials-biotech-radar-mcp"
    }
  }
}
```

### Exposed MCP Tools

- `search_clinical_trials`: Filter and score ClinicalTrials.gov v2 + OpenFDA Drugs@FDA pipelines.
- `lookup_nct_trial_intel`: Targeted inspection of exact `nct_ids` with milestones and FDA linkage.
- `lookup_fda_drug_approvals`: Direct OpenFDA Drugs@FDA NDA/BLA/ANDA query by drug/active ingredient.
- `get_clinical_trials_brief`: Generate `CLINICAL_TRIALS_BRIEF.md` executive Markdown brief.
- `list_intel_sources`: Return official endpoints, Zero-PII/SSRF policy, and DevPulse Labs ecosystem links.

### Exposed MCP Resources

- `clinical-trials-radar://sources`: JSON catalog of official ClinicalTrials.gov v2 & OpenFDA APIs.
- `clinical-trials-radar://pricing`: JSON Pay-Per-Event pricing schedule.

---

## Running Tests

```bash
python3 -B -m unittest discover -s tests -p "test_*.py" -v
```

---

## Upgrade to Production Automation, White-Label Packs & 24×7 Hosted MCP

- **Vertical Toolkit:** [**MCP Production Starter Kit ($29 Solo / $49 Team)**](https://havsoul.gumroad.com/l/mcp-production-starter-kit) — 5 Python stdlib & TypeScript MCP server templates (`stdio` + Streamable HTTP) with DNS-pinned SSRF defense, Zero-PII scrubbing, and PPE budget circuit breakers.
- **Full 10-in-1 Engineering, FinOps, GEO & DevSecOps Suite (Save 60%+):** Unlock the [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle).
- **Automated GitHub CI/CD PR Blocking Gate:** Enforce OpenAPI diffs, security headers, `llms.txt`, and SSRF checks on every PR with [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate).
- **24×7 Hosted Cloud MCP & Apify Store:** Run zero-config scheduled jobs on [Apify Store (`devpulse_labs/clinical-trials-biotech-radar-mcp`)](https://apify.com/devpulse_labs/clinical-trials-biotech-radar-mcp) or wire Claude Desktop, Cursor, and Windsurf directly to [`https://mcp.apify.com/?actors=devpulse_labs/clinical-trials-biotech-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/clinical-trials-biotech-radar-mcp) · [GitHub Source](https://github.com/allengoldon/clinical-trials-biotech-radar-mcp).
