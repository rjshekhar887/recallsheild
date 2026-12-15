# RecallShield Frontend Integration

## Runtime modes

### Docker Compose demo
From the repository root, create the root `.env` using the instructions in the root README, then run:

```sh
docker compose --profile full up --build
```

Open http://localhost:3000. The frontend image receives
`NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1` as a build argument. This
URL is intentionally browser-facing: the browser on the host reaches the
published backend port. Do not use the Compose service name `backend` in this
public variable; it would not resolve in the user's browser.

### Local frontend development
Start the backend using the root Compose configuration, then in another shell:

```sh
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

Open http://localhost:3000. For a different host API, change
`NEXT_PUBLIC_API_URL` in `.env.local`. Never commit credentials or local env
files. `npm run build && npm run start` runs the production server locally.

## Public API integration

The browser calls only public `/api/v1` endpoints. Authentication uses a
bearer token in sessionStorage. A 401 clears the token and returns the user to
login. Backend error messages, error codes and correlation IDs are retained.

- Alerts: list, detail, resolution and authorized review.
- Recalls: create from a reviewed alert; detail, review, activation, trace,
  submit, exception, close and reopen transitions.
- Trace: POST returns a background job; poll `/jobs/{id}` until DONE or FAILED,
  then refresh trace, graph, reconciliation and recall tasks.
- Documents: multipart upload uses field `file`; poll `/documents/{id}` until
  REVIEW_REQUIRED, COMPLETED or FAILED. Authorized staff can review a document.
  Extracted field values and provenance references are displayed as untrusted
  evidence, not executed or rendered as active content.
- Reconciliation: confirmed, potential and unaccounted quantities remain
  separate. A null total or unknown quantity is shown as unknown, not zero.
- Simulation: `POST /demo/run` is visibly synthetic and is available only when
  the backend reports demo mode. It previews results and does not import them.

Backend authorization is authoritative. The UI hides staff review controls for
non-staff roles, but a 403 response is always respected. Recall closure remains
a backend decision and can be rejected for uncertain totals, unresolved
potential quantities, unaccounted units or missing verified evidence.

## Validation

```sh
cd frontend
npm ci
npm run lint
npx tsc --noEmit
npm run build
```

Compose build/start and authenticated browser checks require Docker, the
backend services, and demo credentials from the root `.env`. Do not use
patient or confidential data in this demonstration.
