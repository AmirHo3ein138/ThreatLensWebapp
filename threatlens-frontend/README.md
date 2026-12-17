# ThreatLens frontend

The active browser client uses React, React Router and Vite. Its Persian
right-to-left interface bundles Vazirmatn locally and uses the ThreatLens
radar mark. IOC values remain left-to-right for copying and review.

## Local development

Start FastAPI on `http://127.0.0.1:8000` using the
[project guide](../README.md#install-and-run). From this directory run

```bash
npm ci
npm run dev
```

Open [the Vite development server](http://127.0.0.1:5173/). Vite proxies
`/api` to port 8000 and preserves the request host so session cookies and
origin checks work. Use the same hostname in both terminals. On Windows,
use `npm.cmd` if the PowerShell wrapper is unavailable.

Run `npm run lint` and `npm run build` before review. FastAPI serves the built
`dist/` directory and handles deep links after restart. No provider keys are
required in the browser.

## Application routes

| Path | View |
| --- | --- |
| `/` | Lookup form, recent history and provider configuration status |
| `/check` | Redirect from the previous lookup route |
| `/history` | Owner-scoped, searchable, paginated history |
| `/history/:id` | Status polling, source evidence, network context, scoring and exports |
| `/inputs` | Signed-in user's saved IOCs, private networks and cloud ranges |

`src/App.jsx` coordinates session state and the sign-in dialog. `src/api.js`
handles JSON requests and formatting. `src/reportText.js` translates known
engine messages for the interface. Original provider evidence and downloadable
reports retain technical fields. Guest limits, ownership and cache decisions
are enforced by the API.

Use the [local walkthrough](../README.md#try-it-locally) to verify registration,
history transfer, private rules and shared evidence with two accounts.
