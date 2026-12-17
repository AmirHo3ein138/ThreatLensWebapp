# ThreatLens Webapp

**A local IOC search and investigation workspace for SOC analysts.**

ThreatLens brings reputation checks, network context, source coverage and past
investigations into one Persian, right-to-left web interface. It runs on one
computer with React, FastAPI, the ThreatLens Python engine and SQLite.

[Install and run](#install-and-run) · [Try it locally](#try-it-locally) ·
[API and architecture](docs/architecture.md) · [From the CLI to FastAPI](docs/core-to-fastapi.md) ·
[Contributing](CONTRIBUTING.md)

## Why this project exists

Amirhossein Mousavi built the original script while working as a SOC analyst.
A single alert could mean opening several threat intelligence portals, looking
up the same indicator of compromise (IOC) in each one, comparing timestamps and
verdicts, checking who owns an IP address and recording the evidence. Repeating
those steps across alerts consumes analyst time and provider quotas. A shared
cloud IP or an internal asset also needs context before an analyst can act.

The Python tool automated collection and reporting. Our **Software Design**
course group is turning that workflow into a web application. Analysts can now
return to a report, see which sources responded and apply their own network
rules without sharing their notes with other accounts.

Our longer-term goal is a locally developed IOC search engine for individual
analysts, private cybersecurity companies and public-sector security teams.
This release is a **student project for local use**. It relies on external
intelligence services for live evidence. Public hosting, enterprise identity,
multi-tenant operations and independent threat datasets remain future work.

## What works today

| Area | Behavior |
| --- | --- |
| Lookup | Submit one IPv4, IPv6, domain, HTTP(S) URL, MD5, SHA-1 or SHA-256. The engine normalizes supported defanged input. |
| Guest access | Each browser identity gets three accepted searches. The fourth requires local sign-in or registration. |
| Accounts | Create a local account, sign in, sign out and resume a pending fourth search. No default password is installed. |
| Reports | Review detection counts, evidence from each source, network context, score contributions and recommendations. Download JSON or TXT. |
| History | Search and page through your own investigations. Opening an entry reads its stored result without another lookup. |
| Personal inputs | Add, edit and delete saved IOCs, IPv4/IPv6 ranges, APN and critical assets, and personal cloud ranges. |
| Shared evidence | Reuse the same normalized IOC across accounts for 24 hours while keeping each user's history and personal overlays separate. |

The browser accepts hashes. Local file hashing and batch input are available
through the CLI. The web API accepts neither file uploads nor server file paths.

## Install and run

Use Python 3.11–3.13, Node.js 22.12+ or 24, npm and a modern browser with
cookies enabled. Run the commands from the **repository root**. Use an editable
Python installation so the application can find the repository's built assets.
SQLite is included with Python.

### Windows PowerShell

For a fresh checkout, install the dependencies and build the frontend once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c backend/requirements-lock.txt -e "./backend[dev]"
if (-not (Test-Path -LiteralPath 'backend/.env')) {
    Copy-Item -LiteralPath 'backend/.env.example' -Destination 'backend/.env'
}
npm.cmd --prefix threatlens-frontend ci
npm.cmd --prefix threatlens-frontend run build
```

Start the application with the following command on each subsequent run.

```powershell
.\scripts\start-local.ps1
```

If scripts are restricted, run the underlying server directly.

```powershell
.\.venv\Scripts\python.exe -m uvicorn threatlens.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

### Linux or macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -c backend/requirements-lock.txt -e './backend[dev]'
test -f backend/.env || cp backend/.env.example backend/.env
npm --prefix threatlens-frontend ci
npm --prefix threatlens-frontend run build
.venv/bin/python -m uvicorn threatlens.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [ThreatLens](http://127.0.0.1:8000/). The same process serves the
[API documentation](http://127.0.0.1:8000/docs) and
[health check](http://127.0.0.1:8000/api/health). Stop it with **Ctrl+C**.
Use one process per data directory. On Windows, `.\scripts\start-local.ps1 -Port 8010`
selects a different port. Rebuild the frontend after changing its source and
restart the server after changing configuration.

### Upgrading an existing installation

Stop the old server and back up your configured data directory first. Startup
applies versioned migrations to `history.sqlite3` automatically. Records from
the first schema have no verified owner. They stay in SQLite and are excluded
from web account history. Accounts created now receive only their own records
and the current browser's unclaimed guest history.

## Try it locally

1. Open a fresh browser profile. Submit `192.0.2.1`, `192.0.2.2` and `192.0.2.3`.
   These documentation addresses exercise local policy without external lookups.
2. Reload the page. Submit `192.0.2.4` and create a local account when prompted.
   The pending search resumes. Open History to see all four entries.
3. In Inputs, create a personal cloud range named `Lab cloud` with value
   `192.0.2.0/24`. Submit `192.0.2.1` again. The new report shows the custom
   match. The earlier saved report retains its original context.
4. Sign out and create a second account. Its history starts empty. Searching
   for the same indicator within 24 hours reuses eligible evidence without
   exposing the first account's cloud label or report.

Registration requires a 3–40 character username starting with an ASCII letter
or digit. Subsequent characters may also include `_`, `.` and `-`. Passwords
must contain 8–128 characters. Sessions expire after 12 hours. The guest quota
uses an opaque browser cookie with a one-year lifetime and a counter in SQLite.
Reloading, restarting the server or logging out preserves the counter. Clearing
cookies or changing profiles creates a new browser identity. This limit is
intended for a local demonstration.

## Configure data sources

Edit `backend/.env` locally. Use [the example](backend/.env.example) for names
and leave unused keys empty. Existing environment variables take precedence.

| Service | Variable |
| --- | --- |
| VirusTotal | `VT_API_KEY` |
| AbuseIPDB | `ABUSEIPDB_API_KEY` |
| AlienVault OTX | `OTX_API_KEY` |
| ThreatFox | `THREATFOX_API_KEY` |
| URLhaus | `URLHAUS_API_KEY` |
| MalwareBazaar | `MALWAREBAZAAR_API_KEY` |
| Pulsedive | `PULSEDIVE_API_KEY` |
| Optional domain WHOIS | `WHOIS_API_KEY` |

A configured key means a value is present. Availability and quotas depend on
the service. Providers without keys are marked as skipped. Public IP lookups
can still contact the IP context service and retrieve official cloud ranges
without reputation keys. Only submit indicators you are permitted to share
with the applicable services. Keep credentials, private URLs and incident
data out of Git.

### Organization and personal rules

- The engine reads published ranges for ArvanCloud, Cloudflare, Amazon
  CloudFront, Fastly and Google Cloud. Personal cloud matches appear alongside
  official matches and are marked separately.
- The Inputs page stores rules for the current account. Use a canonical CIDR
  such as `10.20.0.0/16`. A single address is stored as a host network.
  The most specific matching asset supplies the label. An external lookup
  restriction on any matching rule takes priority.
- Protection affects the recommendation. The external lookup setting controls
  whether collection is allowed. A personal rule cannot override the engine's
  restrictions on non-public addresses or site policy.
- To apply shared policy, copy [organization.example.json](backend/organization.example.json)
  to `backend/organization.json` and set `THREATLENS_ORG_FILE=organization.json`.
  Treat site-wide labels and notes as visible to everyone using the instance.
- `THREATLENS_DATA_DIR` changes the default repository `data/` directory.
  Relative configuration paths resolve from the environment file's directory.

### Interpreting a report

The ring uses VirusTotal's malicious and total vendor counts when provided.
Otherwise it shows the number of sources reporting positive evidence among
those that answered successfully. Missing coverage remains visible. The
`evidence-v1` score combines signal strength, source weights, freshness and
related-source grouping. It is a heuristic from 0 to 100. A missing score
means there was insufficient evidence to calculate one.

| Verdict | Meaning |
| --- | --- |
| `HIGH_RISK` | Positive evidence reached a score of at least 70. |
| `SUSPICIOUS` | Positive evidence was present below that threshold. |
| `NO_KNOWN_THREAT` | All applicable sources answered successfully with no positive evidence. |
| `INCONCLUSIVE` | Some sources answered without positive evidence and coverage was incomplete. |
| `UNKNOWN` | No applicable source produced usable evidence. |

The analyst decides how to respond. ThreatLens performs no automated blocking.

### History and cache

Each accepted search gets a unique ID and its own snapshot in
`data/history.sqlite3`. Repeating a search, including a cache hit, consumes a
guest slot. Viewing a stored report, filtering history and downloading an
export do not. Invalid submissions and full queues leave the quota untouched.

`data/cache.sqlite3` holds reusable evidence for the same normalized indicator,
type and collection configuration. The 24-hour window starts when evidence is
saved and crosses midnight. Hits retain the original analysis time and do not
extend expiry. Personal labels and notes are applied after reuse. Local-only
personal rules bypass shared evidence. Complete provider failures are retried
on the next lookup. The web UI cannot force a new provider call during the
reuse window. See [the data flow](docs/architecture.md) for exceptions and
the underlying engine caches.

Keep both databases private. Local filesystem access can reveal saved
investigations. Cache expiry controls reuse and does not erase search history.

## Repository layout

```text
backend/
  src/threatlens/
    core/              Python engine, providers, scoring and CLI reporting
    api/               FastAPI routes and input validation
    services/          Accounts, queue, evidence reuse and personalization
    db/                SQLite repositories and SQL migrations
    main.py            FastAPI lifecycle and static frontend
    cli.py             Console entry point
  tests/               Offline core and web tests
threatlens-frontend/
  src/                 React pages, components, styles and API client
  public/              Static assets
scripts/               Local Windows launcher
docs/                  Architecture and migration notes
.github/workflows/     Automated checks
```

## Development and verification

For live frontend development, start FastAPI on port 8000, then run
`npm --prefix threatlens-frontend run dev` in another terminal. Open
[the Vite server](http://127.0.0.1:5173/). Its `/api` proxy preserves the
browser host. See the [frontend guide](threatlens-frontend/README.md).

Run the checks from PowerShell after installation.

```powershell
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m ruff format --check backend
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
.\.venv\Scripts\threatlens-cli.exe --version
npm.cmd --prefix threatlens-frontend run lint
npm.cmd --prefix threatlens-frontend run build
```

On Linux or macOS use `.venv/bin/python`, `.venv/bin/threatlens-cli` and `npm`.
The automated tests use temporary storage and synthetic evidence. Live keys
are unnecessary. To exercise the original console workflow offline, run
`threatlens-cli 192.0.2.1 --offline --json` with the environment activated.

## Origins and next steps

The engine is a maintained source snapshot of ThreatLens 2.2.0 from
[SOC_Automation_Tools at 2370b5c](https://github.com/AmirHo3ein138/SOC_Automation_Tools/commit/2370b5cb5f93d3c0dc60e0093b1c65586784b6b5).
Updates are reviewed in this web repository. See
[From the CLI to FastAPI](docs/core-to-fastapi.md) for implementation choices.

Future work includes browser-side file hashing, batch investigations,
analyst feedback on scoring, retention controls, deployment hardening and
formal evaluation before broader use. Repository documentation, identifiers,
comments and commit messages use English. The analyst interface uses Persian.

Amirhossein Mousavi created the original engine. Web development continues as
a Software Design group project. A distribution license has yet to be selected.
Provider access remains subject to each service's terms and quotas.
