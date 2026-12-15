# RecallShield AI
A recall isn't complete until every affected unit is accounted for.

Start with [contracts](contracts/README.md) and AGENTS.md. The integration branch is develop. Review the foundation before depending on it. Only the backend writes shared business state. This prototype provides operational tracking and has no regulatory authority.

## Run a local demo
Use Docker Compose v2 and a fresh checkout. Generate local secrets only once in the repository root.

```sh
python -c "from pathlib import Path; import secrets; p=Path('.env.example').read_text().splitlines(); open('.env','x').write('\\n'.join(x+secrets.token_hex(32) if x.endswith('=') else x for x in p)+'\\n')"
docker compose up --build
```

Visit http://localhost:8000/docs and use admin11 with DEMO_PASSWORD from the local .env. Get a token through POST /api/v1/auth/login and paste access_token into Authorize. PostgreSQL, backend and worker run by default. The demonstration uses synthetic data and simulated services. Never upload patient data.

- [Backend setup](backend/README.md)
- [Integration handover and demo](backend/INTEGRATION.md)
- [Architecture, database and validation](docs/backend/architecture.md)
- [Machine-readable API](contracts/openapi.yaml)
