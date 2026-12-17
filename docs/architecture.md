# Architecture and API contracts

## Deployment boundary

ThreatLens runs as a single local application. FastAPI owns the HTTP routes
and serves the Vite build from `threatlens-frontend/dist`. In development Vite
proxies `/api` to the same FastAPI server. The server uses one background
worker, one long-lived `Scanner` and two SQLite files under the configured
data directory. A file lock prevents a second worker process from using that
directory.

```mermaid
flowchart TD
    UI[Persian React workspace] --> API[FastAPI routes]
    API --> Identity[Browser identity and account session]
    Identity --> History[(history.sqlite3)]
    API --> Inputs[Personal inputs]
    Inputs --> History
    API --> Queue[Validated submission and bounded queue]
    Queue --> History
    Queue --> Worker[Single scan worker]
    Worker --> Policy[Personal network restrictions]
    Policy -->|Local only| Local[Local engine policy]
    Policy -->|Eligible| Cache[(cache.sqlite3)]
    Cache -->|Miss| Scanner[ThreatLens scanner]
    Scanner --> Providers[Eligible sources and context feeds]
    Scanner -->|Base evidence| Cache
    Cache -->|Hit| Overlay[Apply personal context]
    Scanner --> Overlay
    Local --> Overlay
    Overlay --> History
    History -->|Owner scoped snapshot| API
```

## Identity and access

1. `GET /api/session` returns the current username, free limit and remaining
   quota. A new browser receives an opaque `tl_browser` cookie with a lifetime
   of 365 days. The browser has to return its cookie to submit a guest scan.
2. SQLite stores digests of the random browser and session tokens. The browser
   cannot change its quota by editing a count. The conditional update and new
   scan row share a `BEGIN IMMEDIATE` transaction. The database permits at
   most three accepted guest submissions per browser identity.
3. Registration stores a per-account salt and scrypt password hash. Account
   names are unique without regard to ASCII case. Authentication attempts are
   throttled in the application process. Login or registration issues a
   12-hour `tl_session` cookie and transfers only the current guest's
   unclaimed scans to the authenticated user in one transaction.
4. Cookies use `HttpOnly` and `SameSite=Strict`. HTTPS requests also set
   `Secure`. Logout invalidates the session token in SQLite. The browser
   identity and its previous quota survive. Cookies are scoped to a host,
   so use the same hostname throughout local tests.
5. The UI sends `X-ThreatLens-Account` on scan submission. The server rejects
   mismatches to avoid submitting from a stale tab under a different policy.
   The header never grants account access. The server derives ownership from
   cookies and database state. Other accounts receive `404` for private IDs.

Guest access is per browser. A new profile or cleared cookies creates another
guest. Anyone sharing one guest profile can see that profile's unclaimed
history. Use separate browser profiles on a shared workstation. The current
release has local self-registration and no account recovery or administrator
roles.

## Endpoints

Use same-origin JSON requests with cookies enabled. Interactive schemas are
available at [Swagger UI](http://127.0.0.1:8000/docs). The examples below use
the local application origin. Identifiers are returned by the API.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Application and engine versions |
| GET | `/api/providers` | Provider support and key presence without key values |
| GET | `/api/session` | Bootstrap a browser identity or read the current session |
| POST | `/api/auth/register` | Create a local account and sign in, returning 201 |
| POST | `/api/auth/login` | Sign in with a username and password |
| POST | `/api/auth/logout` | Revoke the current session and return guest state |
| POST | `/api/scans` | Validate one IOC and enqueue a scan, returning 202 |
| GET | `/api/scans?limit=20&offset=0&q=` | Filter and page through the caller's history |
| GET | `/api/scans/{id}` | Read status and report for one owned scan |
| GET | `/api/scans/{id}/export?format=json` | Download a completed JSON or TXT snapshot |
| GET | `/api/inputs` | List the signed-in user's saved indicators and ranges |
| POST | `/api/inputs` | Add a validated input, returning 201 |
| PUT | `/api/inputs/{id}` | Replace a personal input |
| DELETE | `/api/inputs/{id}` | Delete a personal input, returning 204 |

### Sample request sequence

This PowerShell example uses one cookie jar. It consumes one guest search.

```powershell
$base = 'http://127.0.0.1:8000/api'
Invoke-RestMethod "$base/session" -SessionVariable browser
$job = Invoke-RestMethod "$base/scans" -Method Post -WebSession $browser -ContentType 'application/json' -Body '{"ioc":"192.0.2.1"}'
do {
    Start-Sleep -Milliseconds 500
    $scan = Invoke-RestMethod "$base/scans/$($job.id)" -WebSession $browser
} while ($scan.status -in @('queued', 'running'))
$scan.status
$scan.report
```

Authentication requests take `username` and `password`. A saved network
request to `POST /api/inputs` can use this body.

```json
{
  "kind": "cloud",
  "value": "192.0.2.0/24",
  "label": "Lab cloud",
  "notes": "Documentation network",
  "protect": true,
  "external_lookup": false
}
```

Supported kinds are `asset`, `internal`, `critical`, `apn`, `cloud` and `ioc`.
`country_code` and `isp` are optional network context. CIDRs require the
network address. IP literals are converted to host networks. Saved IOCs
are shortcuts for future submissions. Adding one does not trigger a scan.

### Errors

| HTTP status | Typical cause |
| --- | --- |
| 401 | Guest limit, missing sign-in, missing browser bootstrap, stale account or invalid credentials |
| 403 | Request origin differs from the application origin |
| 404 | Unknown route, missing record or another owner's record |
| 409 | Duplicate account or input, signed-in account switch or incomplete export |
| 422 | Invalid parameters, sensitive URL, unexpected payload fields or forced refresh |
| 429 | Queue at capacity or too many authentication attempts |

## Execution and persistence

A valid submission returns a new ID with status `queued`. The worker marks
it `running` and then `completed` or `failed`. An incomplete provider set
can still produce a completed investigation. The frontend polls while a scan
is active. On shutdown the current scan can finish. Leftover queued and
running rows become `interrupted` on shutdown or recovery. A stopped service
does not automatically resubmit an indicator to a provider.

`history.sqlite3` contains users, sessions, guests, inputs and scans.
Completed rows store the original JSON and compact text. Owner filters apply
to the history list, count, detail and export. Existing snapshots are
independent of later rule edits, cache expiry and scoring changes.
`PRAGMA user_version` controls sequential migrations in `db/migrations/`.
Version 2 retains old, unowned rows without assigning them to a new account.

### Shared evidence semantics

- Normalize first. The web cache uses IOC type and canonical value, scoped by
  engine version, enabled provider names, enrichment configuration, offline
  mode, WHOIS availability and a digest of site policy. API key contents,
  usernames, history IDs and personal annotations stay out of the web key.
- Match personal rules against IP literals, including literal hosts inside
  URLs. No DNS resolution is needed. A private rule that forbids external
  lookups or a matching directed broadcast takes the local-only path first.
  It skips the shared report and prevents provider and context calls.
- Otherwise the service looks up the base report in `cache.sqlite3`. Each
  hit is deserialized independently. The TTL is 86,400 seconds from the
  original write with no extension on hits. At expiry the next job goes
  through the scanner. The single worker serializes concurrent cache misses.
- A miss collects evidence through the original engine. The web layer saves
  a sanitized base report before applying personal rules. A report containing
  source errors and zero successful sources is excluded from reuse. A partial
  report with usable evidence remains reusable. The engine's lower-level
  provider, IP context and feed caches have their own lifetimes.
- The most specific asset contributes its metadata. Every matching custom
  cloud is marked separately from automatic feed results. Protection is
  cumulative. Recommendations reflect the current user's context. Store only
  that personalized copy in the caller's history.
- `report.created_at` is the evidence time, `submitted_at` is this request's
  time, and `reused` indicates a report cache hit. Reloading a saved report
  never charges quota. Repeating a lookup creates another history row.

## Operational boundaries

Bind to `127.0.0.1`. API responses use `Cache-Control: no-store`. Origin and
host checks constrain browser requests. Keep `backend/.env` and the entire
runtime directory private. History, cache values and reports can contain
sensitive indicators in readable form. The local launcher disables access
logs so history filter arguments do not appear in the terminal. The
application has no automatic history retention policy. Before wider
deployment, evaluate access controls, shared-cache visibility, backup,
account lifecycle, provider contracts and data retention.
