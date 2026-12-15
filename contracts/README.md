# v1.0.0 · initial agreement
Open openapi.yaml (JSON syntax is valid YAML) in Swagger Editor. Reference schemas/models.json#/$defs/TraceResult etc. The ten fixtures use seed 42 and only synthetic data. The 1,000 packs include 850 confirmed, 100 potential and 50 unknown. Locations are disjoint final holdings, never summed transfers. Null total or unknown means uncertain. Evidence SHA-256 covers the exact UTF-8 excerpt. Node IDs equal organization IDs, edges preserve transaction IDs. Notification IDs are idempotency keys. Demo requests must never send messages.

Use JWT bearer for public requests except login and probes. Internal requests use INTERNAL_TOKEN bearer and X-Correlation-ID. Members 2 and 3 expose their three AI and four supply endpoints respectively, plus GET /health returning HTTP 200. Only backend calls these endpoints. Member 4 uses public routes, multipart field file and 1-based pagination. Use UTC and UUID strings. Review decisions require a reason and evidence reference. Upload returns a document for polling. Trace returns a job for polling.

Change the typed definitions and registration in backend/app with lead approval. From backend run python export.py and commit regenerated files after validating all consumers.

## v1.1.0 · additive reviewer reads
The frontend can now GET alerts/{id}/resolution and recalls/{id}/trace as staff, plus tasks/{id}/history and documents/{id}/content as staff or owner. Content is base64 and untrusted. Never render active documents inline. Internal service payloads are unchanged.
