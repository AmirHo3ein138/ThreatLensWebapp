# From the ThreatLens CLI to FastAPI

The web application uses a snapshot of the ThreatLens 2.2.0 engine from
[SOC_Automation_Tools](https://github.com/AmirHo3ein138/SOC_Automation_Tools/commit/2370b5cb5f93d3c0dc60e0093b1c65586784b6b5).
The original console entry point remains available as `threatlens-cli` in this
repository. Both entry points call the same Python scanner.

## What changed at each boundary

| Original responsibility | Web implementation | Reason |
| --- | --- | --- |
| Run a Python script, parse flags and prompt for input | [main.py](../backend/src/threatlens/main.py) starts FastAPI and mounts the built React application. [cli.py](../backend/src/threatlens/cli.py) retains command-line parsing. | Each interface can evolve independently. |
| Read local keys and organizational policy | [core/config.py](../backend/src/threatlens/core/config.py) resolves `backend/.env` and the data directory when the service starts. | Keep provider credentials on the server and make paths independent of the working directory. |
| Accept a typed indicator | [api/routes.py](../backend/src/threatlens/api/routes.py) validates JSON. [services/scans.py](../backend/src/threatlens/services/scans.py) reuses the detector and URL checks. | Reject invalid or sensitive input before creating a job or charging quota. |
| Identify a terminal operator implicitly | [services/identity.py](../backend/src/threatlens/services/identity.py) resolves the browser and account session. | Associate each submission with a guest or user and enforce the three-search allowance. |
| Call `Scanner.scan()` synchronously | A single worker pulls accepted jobs from a bounded queue and invokes the scanner. | The HTTP request can return a job ID while provider calls are pending. |
| Apply network and organization policy | [db/inputs.py](../backend/src/threatlens/db/inputs.py) matches personal CIDRs. The scanner accepts a keyword-only `local_only` flag that disables external collection before provider and context work starts. | Preserve stricter rules for each user. Existing CLI calls retain their behavior. |
| Reuse daily CLI journals | [services/reports.py](../backend/src/threatlens/services/reports.py) creates a separate 24-hour shared cache using the engine's SQLite cache class. | Reuse eligible evidence across midnight and users while keeping notes private. |
| Format a console report | [db/history.py](../backend/src/threatlens/db/history.py) stores a personalized `ScanReport.to_dict()` and compact text for each submission. | Reopen and export the original result without another API call. |
| Display Rich output | [React pages](../threatlens-frontend/src/pages/) consume structured report fields. | Present Persian labels and explanations while retaining exact IOC strings, source names and original evidence. |

## Follow one search

1. The browser obtains its session and submits `{"ioc":"192.0.2.1"}`.
2. FastAPI validates the payload and resolves an owner. The service normalizes
   the value. SQLite atomically creates the job and charges a guest slot if
   applicable. The response carries the ID and `queued` status.
3. The worker marks the job as running and evaluates personal network
   restrictions. A permitted cache hit yields a new in-memory copy. A miss
   calls `Scanner.scan()` directly. The CLI's daily report directory is
   omitted for web calls.
4. The engine classifies the documentation IP locally. Applicable providers
   report skipped collection. The assessment reflects missing evidence.
   For an eligible public IOC the original provider adapters can collect
   concurrently and the same assessment function evaluates their evidence.
5. The service saves reusable base evidence separately from private context,
   applies the account's own network labels and recommendations, and stores the
   completed report. The browser reads it through the owner-checked job URL.

## What stays in the engine

Package-relative imports let FastAPI and the CLI share detector logic,
provider parsing, transport limits, cloud feeds, organization matching,
`evidence-v1` scoring and report models. No subprocess or terminal scraping
is involved. The web service never accepts a path to a file on the server.
The CLI retains local hashing, batch input and daily report files.

The [API tests](../backend/tests/web/test_api.py) exercise ownership, guest
limits, stale tabs, migration, exported reports, network rules and the
86,399/86,400 second boundary with temporary storage. The
[core regression suite](../backend/tests/core/) covers the original engine
and console behavior. See [Architecture](architecture.md) for the full data flow.
