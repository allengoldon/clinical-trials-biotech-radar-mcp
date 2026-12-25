# ClinicalTrials.gov v2 & OpenFDA Biotech Intelligence Radar MCP

**Track clinical trial pipelines, imminent readout milestones, and FDA Drugs@FDA NDA/BLA approvals across official ClinicalTrials.gov API v2 and OpenFDA with `0–100` commercial urgency & competitive density scoring — zero scraping, zero required API keys.**

| ☁️ Try Hosted Cloud MCP (24×7) | ⚡ Run Zero-Install via `uvx` | 📄 White-Label Preview & Starter Kit |
| --- | --- | --- |
| [**Launch on Apify Cloud MCP →**](https://mcp.apify.com/?actors=devpulse_labs/clinical-trials-biotech-radar-mcp)<br>[Apify Store (`devpulse_labs`)](https://apify.com/devpulse_labs/clinical-trials-biotech-radar-mcp) | [**Copy `.vscode/mcp.json` & `uvx` →**](#quick-start-zero-install-uvx--ide-mcp-setup)<br>[GitHub Source](https://github.com/allengoldon/clinical-trials-biotech-radar-mcp) | [**Preview White-Label RegTech PDF (`Cmd/Ctrl+P`) →**](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html)<br>[**Buy MCP Starter Kit ($29/$49)**](https://havsoul.gumroad.com/l/mcp-production-starter-kit) · [**All-Access ($99/$149)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |

> **Free Browser Sandboxes, Playbook & CI Gate:** [**Free MCP Client Sandbox Tester**](https://allengoldon.github.io/mcp-client-sandbox-tester/) · [**Free MCP Config Studio**](https://allengoldon.github.io/mcp-config-studio/) · [**MCP Server SSRF & DNS-Pinning Production Guide**](https://allengoldon.github.io/guides/mcp-server-ssrf-dns-pinning-production-guide.html) · [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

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

## Quick Start: Zero-Install `uvx` & IDE MCP Setup

No third-party dependencies required for local CLI or MCP stdio mode (Python 3.9+ standard library only).

### 1. Run Immediately via `uvx` (Zero Clone)

```bash
# Search Phase 3 industry NSCLC trials with pembrolizumab via uvx
uvx --from git+https://github.com/allengoldon/clinical-trials-biotech-radar-mcp \
  clinical-trials-biotech-radar-mcp \
  --condition "non-small cell lung cancer" \
  --intervention "pembrolizumab" \
  --phases "PHASE3" \
  --format markdown

# Local CLI run exporting JSON + CLINICAL_TRIALS_BRIEF.md
python3 -B -m src.main \
  --condition "non-small cell lung cancer" \
  --intervention "pembrolizumab" \
  --phases "PHASE3" \
  --sponsor-classes "INDUSTRY" \
  --lookback-days 180 \
  --output-json ./out/trials_report.json \
  --output-md ./out/CLINICAL_TRIALS_BRIEF.md
```

### 2. VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "clinical-trials-biotech-radar": {
      "type": "stdio",
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/clinical-trials-biotech-radar-mcp",
        "clinical-trials-biotech-radar-mcp",
        "--mcp"
      ]
    }
  }
}
```

### 3. Claude Desktop / Cursor / Windsurf (`mcp.json`)

```json
{
  "mcpServers": {
    "clinical-trials-biotech-radar": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/clinical-trials-biotech-radar-mcp",
        "clinical-trials-biotech-radar-mcp",
        "--mcp"
      ]
    }
  }
}
```

### 4. Hosted Cloud MCP (24×7 Zero-Maintenance)

- **One-Click Cloud MCP:** [`https://mcp.apify.com/?actors=devpulse_labs/clinical-trials-biotech-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/clinical-trials-biotech-radar-mcp)
- **Apify Store Actor:** [`https://apify.com/devpulse_labs/clinical-trials-biotech-radar-mcp`](https://apify.com/devpulse_labs/clinical-trials-biotech-radar-mcp)

---

## Free CLI/MCP vs. Commercial Production Kits ($29–$49 / $99–$149 Bundle)

| Capability | Free Open-Source CLI & MCP (MIT) | [MCP Production Starter Kit ($29 Starter / $49 Pro)](https://havsoul.gumroad.com/l/mcp-production-starter-kit) | [DevPulse All-Access Bundle ($99 Solo / $149 Team)](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |
| --- | :---: | :---: | :---: |
| Live ClinicalTrials.gov v2 + OpenFDA Drugs@FDA catalyst JSON + MD | ✅ | ✅ | ✅ |
| `uvx` Stdio MCP Server + Apify Cloud MCP integration | ✅ | ✅ | ✅ |
| **5 Hardened Python & TypeScript MCP Server Templates (DNS-Pinned SSRF + PPE Guards)** | — | ✅ | ✅ |
| **White-label Print/PDF Compliance Dossiers & Regulatory Kits** ([Live Preview](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html)) | — | — | ✅ |
| **All 10+ RegTech, DevSecOps, AI FinOps, GEO/SEO & MCP Starter Kits (Save 60%+)** | — | — | ✅ |
| **Pricing Model** | Free (MIT) / Pay-Per-Event on Apify | **One-time purchase (Commercial source license)** | **One-time purchase (All future v1.x updates)** |

---

## Key Capabilities

- **100% Official Free Public JSON APIs (Zero Scraping, Zero Required Keys):**
  - **ClinicalTrials.gov API v2:** `https://clinicaltrials.gov/api/v2/studies` (U.S. NIH / NLM public registry).
  - **OpenFDA Drugs@FDA API:** `https://api.fda.gov/drug/drugsfda.json` (works without auth; optional `openfdaApiKey` for higher rate limits).
- **Deterministic 0–100 Commercial Urgency & Competitive Density Scoring:** Scores phase maturity, industry sponsorship, enrollment scale, primary readout proximity (`IMMINENT_READOUT_90D`, `UPCOMING_READOUT_180D`), and OpenFDA NDA/BLA linkage (`P0_IMMINENT_CATALYST` through `P3_EARLY_DISCOVERY`), plus cohort competitive density (`HIGH_CROWDED`, `MODERATE_COMPETITION`, `WHITE_SPACE_EMERGING`).
- **Strict Zero-PII & SSRF Hardening:** Excludes `responsibleParty`, `overallOfficials`, `centralContacts`, and investigator contacts; restricts HTTPS port `443` strictly to `clinicaltrials.gov` and `api.fda.gov`, blocks private/loopback/CGNAT/link-local/IMDS IPs, validates redirects, and caps payloads at 20 MiB.

---

## Pay-Per-Event (PPE) Pricing & Input Configuration

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `apify-actor-start` | Charged once when a run initializes | `$0.005` |
| `clinicaltrials-api-query` | Charged per ClinicalTrials.gov v2 search page or targeted NCT lookup | `$0.010` |
| `openfda-drug-queried` | Charged per OpenFDA Drugs@FDA regulatory cross-check query | `$0.008` |
| `clinical-trial-scored` | Charged per scored, milestone-parsed trial emitted | `$0.002` |

Example run (2 search pages + 4 OpenFDA checks + 20 scored trials): `$0.005 + 2 × $0.010 + 4 × $0.008 + 20 × $0.002 = $0.097`.

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `condition` / `intervention` | string | `""` | Primary indication (`non-small cell lung cancer`) or drug/target. |
| `nctIds` / `phases` | stringList | `[]` | Exact NCT IDs or phase filters (`PHASE1`–`PHASE4`). |
| `statuses` / `sponsorClasses` | stringList | `["RECRUITING","ACTIVE_NOT_RECRUITING"]` / `[]` | Recruitment status and sponsor class (`INDUSTRY`, `NIH`). |
| `lookbackDays` / `enrichOpenFda` | integer / boolean | `90` / `true` | Update recency window and OpenFDA Drugs@FDA cross-check toggle. |
| `maxOutputItems` / `maxBudgetCents` | integer | `25` / `0` | Max scored trials (`1–200`) and optional soft budget cap. |

### Exposed MCP Tools & Resources

- **Tools:** `search_clinical_trials`, `lookup_nct_trial_intel`, `lookup_fda_drug_approvals`, `get_clinical_trials_brief`, `list_intel_sources`
- **Resources:** `clinical-trials-radar://sources`, `clinical-trials-radar://pricing`
- **Output Artifacts:** Apify Dataset (`items`), Key-Value Store `OUTPUT`, Key-Value Store `CLINICAL_TRIALS_BRIEF.md`.

---

## Testing

```bash
python3 -B -m unittest discover -s tests -p "test_*.py" -v
```

---

## Upgrade to Production Automation, White-Label Packs & 24×7 Hosted MCP

- **Vertical Toolkit:** [**MCP Production Starter Kit ($29 Starter / $49 Pro)**](https://havsoul.gumroad.com/l/mcp-production-starter-kit) — 5 Python stdlib & TypeScript MCP server templates (`stdio` + Streamable HTTP) with DNS-pinned SSRF defense, Zero-PII scrubbing, and PPE budget circuit breakers ([**White-Label PDF Preview**](https://allengoldon.github.io/previews/us-regulatory-sec-federal-register-dossier.html) — `Cmd/Ctrl+P`).
- **Full 10-in-1 Engineering, FinOps, GEO & DevSecOps Suite (Save 60%+):** Unlock [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle).
- **Automated GitHub CI/CD PR Blocking Gate:** Install [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate) ([Source](https://github.com/allengoldon/devpulse-ai-ready-pr-gate)).
- **24×7 Hosted Cloud MCP & Apify Store:** Run zero-config scheduled jobs on [Apify Store (`devpulse_labs/clinical-trials-biotech-radar-mcp`)](https://apify.com/devpulse_labs/clinical-trials-biotech-radar-mcp) or wire Claude Desktop, Cursor, and Windsurf directly to [`https://mcp.apify.com/?actors=devpulse_labs/clinical-trials-biotech-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/clinical-trials-biotech-radar-mcp) · [GitHub Source](https://github.com/allengoldon/clinical-trials-biotech-radar-mcp).
