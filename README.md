# HK Market Watch

> A serverless data pipeline on AWS that collects, cleans and serves Hong Kong economic and financial open data. Built to run for about **0 USD per month**.

![status](https://img.shields.io/badge/status-in%20progress-orange)
![python](https://img.shields.io/badge/python-3.12-blue)
![cloud](https://img.shields.io/badge/cloud-AWS-232F3E)
![iac](https://img.shields.io/badge/IaC-Terraform-7B42BC)
![license](https://img.shields.io/badge/license-MIT-green)

---

## Table of contents

1. [Why this project](#why-this-project)
2. [What it does](#what-it-does)
3. [Architecture](#architecture)
4. [Data sources](#data-sources)
5. [Tech stack](#tech-stack)
6. [Repository structure](#repository-structure)
7. [Design decisions](#design-decisions)
8. [Reliability and error handling](#reliability-and-error-handling)
9. [Testing and CI](#testing-and-ci)
10. [Cost and security](#cost-and-security)
11. [Roadmap](#roadmap)
12. [Getting started](#getting-started)
13. [Known limitations](#known-limitations)
14. [Author](#author)

---

## Why this project

Hong Kong publishes a large amount of high-quality open data (monetary statistics, exchange rates, interbank rates, property and transport indicators), but it is spread across several APIs with different formats and no history kept for the user.

This project answers one question: **how do you turn unreliable, heterogeneous public APIs into a clean, queryable, versioned dataset, automatically, at almost no cost?**

It is also a deliberate engineering exercise. The goal is not the dashboard, it is the pipeline behind it: resilience, testability, reproducible infrastructure and cost awareness.

## What it does

- **Ingests** data from public Hong Kong APIs on a schedule.
- **Stores** every raw response untouched, so any result can be reproduced or reprocessed.
- **Transforms** raw payloads into a clean, typed, partitioned analytical format.
- **Exposes** the curated data through SQL queries and a simple dashboard.
- **Runs unattended**, with structured logs and alerts when something breaks.

## Architecture

```
 ┌────────────────┐    ┌─────────────────┐    ┌──────────────────┐
 │ HKMA API       │    │ EventBridge     │    │ S3  /raw         │
 │ DATA.GOV.HK    │───▶│ (daily trigger) │───▶│ untouched JSON   │
 └────────────────┘    └────────┬────────┘    └────────┬─────────┘
                                ▼                      │ new object
                       ┌─────────────────┐             ▼
                       │ Lambda: ingest  │    ┌──────────────────┐
                       │ (resilient HTTP │    │ Lambda: transform│
                       │  client)        │    │ clean + validate │
                       └─────────────────┘    └────────┬─────────┘
                                                       ▼
 ┌────────────────┐    ┌─────────────────┐    ┌──────────────────┐
 │ Dashboard      │◀───│ Athena (SQL)    │◀───│ S3  /curated     │
 │ (Streamlit)    │    └─────────────────┘    │ Parquet, by date │
 └────────────────┘                           └──────────────────┘

 Cross-cutting: CloudWatch logs and alarms · IAM least privilege
                Terraform (infra) · GitHub Actions (CI)
```

**Data flow in one sentence:** a scheduler wakes up the ingestion function, which stores raw data in S3; a second function reacts to each new raw file and writes a clean Parquet version; Athena queries it with plain SQL.

A more detailed view lives in [`docs/architecture.md`](docs/architecture.md).

## Data sources

| Source | Content | Access | Notes |
|---|---|---|---|
| HKMA API portal | Interbank rates, exchange rates, banking statistics | Public, no key required | Official, stable schema |
| DATA.GOV.HK | Government open datasets (property, transport, statistics) | Public | Heterogeneous formats |

Only official, public APIs are used. No scraping. Details, licences and update frequencies are listed in [`docs/data-sources.md`](docs/data-sources.md).

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.12 | Standard for data engineering |
| Compute | AWS Lambda | Pay per use, no server to maintain |
| Scheduling | Amazon EventBridge | Native, free at this volume |
| Storage | Amazon S3 | Cheap, durable, decouples compute from storage |
| Format | Apache Parquet | Columnar, compressed, cheap to query |
| Query | Amazon Athena | Serverless SQL directly on S3 |
| Infrastructure | Terraform | Reproducible, reviewable, destroyable |
| CI | GitHub Actions | Automated checks on every push |
| Tests | pytest | Fast unit tests with mocked HTTP |
| Dashboard | Streamlit | Quick, readable data presentation |

## Repository structure

```
hk-market-watch/
├── README.md
├── LICENSE
├── pyproject.toml            # project metadata and tool configuration
├── Makefile                  # common developer commands
├── .env.example              # required variables, no secrets
├── .github/
│   ├── workflows/ci.yml      # lint + tests on every push
│   ├── ISSUE_TEMPLATE/       # ticket template (HKMW-x)
│   └── pull_request_template.md
├── docs/
│   ├── architecture.md       # detailed design
│   ├── data-sources.md       # sources, licences, frequencies
│   ├── cost-analysis.md      # expected and observed costs
│   ├── runbook.md            # what to do when it breaks
│   ├── adr/                  # Architecture Decision Records
│   └── images/               # diagrams
├── src/hkmw/
│   ├── common/               # shared building blocks
│   │   ├── http_client.py    # resilient HTTP client
│   │   ├── config.py         # configuration loading
│   │   ├── logger.py         # structured logging
│   │   └── errors.py         # explicit error types
│   ├── ingestion/
│   │   ├── hkma/             # HKMA-specific logic
│   │   └── datagovhk/        # DATA.GOV.HK-specific logic
│   ├── transformation/       # raw to curated
│   └── handlers/             # thin Lambda entry points
├── infra/terraform/
│   ├── modules/              # reusable building blocks
│   └── envs/dev/             # environment definition
├── dashboard/                # Streamlit application
├── tests/
│   ├── unit/                 # no network, no AWS
│   └── integration/          # against real or emulated services
└── scripts/                  # one-off helper scripts
```

**Principle:** Lambda handlers stay thin. All logic lives in importable modules, so it can be tested without AWS.

## Design decisions

Every significant choice is documented as an Architecture Decision Record in [`docs/adr/`](docs/adr/). Summary:

| # | Decision | Alternative considered | Trade-off accepted |
|---|---|---|---|
| 0001 | Serverless (Lambda + EventBridge) | Containers on ECS or EC2 | Less control over runtime, but near-zero idle cost |
| 0002 | Parquet on S3 + Athena | Managed database (RDS) | No low-latency writes, but far cheaper and enough for analytics |
| 0003 | Strict HTTP client policy | Default library behaviour | More code to maintain, but predictable failures |
| 0004 | Terraform for all infrastructure | Manual console setup | Learning curve, but anyone can rebuild or destroy the stack |

## Reliability and error handling

Public APIs fail. The pipeline assumes it, and the shared HTTP client enforces one policy everywhere:

- **One attempt plus up to three retries** on transient failures.
- **Per-attempt timeout**, so a slow API cannot freeze a function.
- **Retry only what is worth retrying:** server errors (an explicit list of 5xx codes) and rate limiting (429, honouring the `Retry-After` header).
- **Fail fast on client errors:** 400, 401, 403, 404 and 408 are definitive and raise clear, distinct errors instead of being retried blindly.
- **Raw response preserved:** the client returns the body as received, and parsing is a separate step. A schema change upstream can then never destroy collected data.

Failures surface as structured logs and a CloudWatch alarm.

## Testing and CI

- **Unit tests** cover the HTTP client behaviour (success, retried server errors, each definitive error) with mocked responses. No network, no AWS credentials.
- **Integration tests** are kept separate and never run by default.
- **CI** runs linting and unit tests on every push and pull request. A red build blocks merging.
- Work is tracked as small tickets (`HKMW-x`), one branch per ticket, one pull request per ticket.

## Cost and security

- **Target cost: about 0 USD per month**, based on AWS Free Tier and very low data volumes. Observed figures are tracked in [`docs/cost-analysis.md`](docs/cost-analysis.md).
- **AWS Budgets alert** configured before any deployment.
- **IAM least privilege:** each function only gets access to the exact S3 paths it needs.
- **No secrets in the repository.** Only `.env.example` is committed.
- **Everything is destroyable** with a single Terraform command, so nothing keeps billing by accident.

## Roadmap

- [ ] **Week 1:** repository, CI, resilient HTTP client with tests, first source ingested locally
- [ ] **Week 2:** Lambda ingestion, S3 raw storage, daily scheduling
- [ ] **Week 3:** transformation to Parquet, Athena queries, Terraform for the full stack
- [ ] **Week 4:** dashboard, architecture diagram, cost analysis, final documentation

**Possible next steps:** data quality checks, additional sources, bilingual (English / Traditional Chinese) labels, backfill of historical data.

## Getting started

**Prerequisites:** Python 3.12 and GNU Make (preinstalled on macOS and Linux; on Windows, use WSL).

1. Clone the repository and move into it.
2. Run `make install` to create a virtual environment in `.venv` and install the project with its development tools. If your Python 3.12 binary has another name, run `make install PYTHON=<your-binary>`.
3. Run `make test` to execute the test suite. Running `make` alone does the same.
4. Run `make lint` to check code style and formatting without modifying any file. Run `make format` to fix formatting.
5. Run `make format` to reformat the code in place.

No activation of the virtual environment is needed: the Makefile calls the tools directly.

> Configuration through `.env` and AWS deployment instructions will be documented when the features that need them are built.

## Known limitations

- Data is collected from the start date of the project only, history is not backfilled yet.
- Relies on third-party public APIs: availability and schema are outside my control.
- Single environment (`dev`). No production hardening such as multi-account setup.
- Dashboard is intentionally minimal.

## Author

**Pierrick Boyer** · IT professional, relocating to Hong Kong
[LinkedIn](https://www.linkedin.com/in/pierrick-boyer-62a2b51a7) · [Email](mailto:pierrick-boyer-hk@gmail.com)

## License

Released under the MIT License. Data remains the property of its respective publishers and is used under their open data terms.
