# RecallShield frontend

Next.js 16 + React 19 frontend for the public RecallShield API.

## Local development

```sh
cp .env.example .env.local
npm ci
npm run dev
```

Open http://localhost:3000. The backend must be available at the URL configured
by `NEXT_PUBLIC_API_URL` (default `http://localhost:8000/api/v1`).

## Docker Compose

From the repository root, configure the root `.env` as described in the root
README, then run `docker compose --profile full up --build`. Open
http://localhost:3000. The image builds with the browser-accessible API URL
`http://localhost:8000/api/v1`.

See [INTEGRATION.md](./INTEGRATION.md) for the recall, trace, document and
simulation workflows, role handling and validation commands.
