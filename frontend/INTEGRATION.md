# RecallShield Frontend Integration

## Module
Member 4 – Frontend Developer

## Technology
- Next.js 16.5.1
- React 19.3.1
- TypeScript
- Tailwind CSS 4.3.3

## Setup
Run these commands:
- cd frontend
- npm install
- npm run dev

Open http://localhost:3000

## Environment
API base URL:
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1

Use frontend/.env.local for local configuration.
Never commit .env.local or real credentials.

## Public API integration
- POST /auth/login
- GET /auth/me
- GET /dashboard/summary
- GET /alerts
- GET /recalls
- POST /recalls
- GET /inventory
- GET /tasks
- GET /notifications
- GET /audit-logs
- POST /documents/upload

Document upload uses multipart form data with field name file.
Authentication uses a bearer token stored in browser sessionStorage.

## Safety
- Frontend does not call internal backend endpoints.
- No fabricated recall records or regulatory alerts are displayed.
- A regulatory alert is not automatically a formal recall order.
- Recall activation and closure require authorized human decisions.
- Demo requests must never send messages.
- Frontend does not initiate real notification dispatch.

## Error handling
API client handles network errors and unsuccessful HTTP responses.
Dashboard and module views display loading and error states.

## Validation
- TypeScript: passed
- ESLint: passed
- Production build: passed

## Integration limitations
Backend was unavailable during local frontend validation.
Live API integration, authentication, CORS and real backend responses still require verification.

Document upload currently displays the upload response.
Document status polling remains pending.
Pagination behaviour requires verification against the backend contract.

## Production
Run npm run build and npm run start from the frontend directory.
