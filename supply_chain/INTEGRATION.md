# Supply Chain Engine — Integration Handover

## Contract status

The service implements the shared request and response shapes for the four Member 3 internal endpoints. Shared fixture payloads are stored in `tests/fixtures/` for local compatibility checks.

## Implemented

- Strict Pydantic models for graph, trace, notification, and simulation contracts.
- Duplicate transaction ID suppression in graph output.
- Unknown sender and recipient node representation.
- Batch-canonical trace using the batch UUID and graph reachability.
- Inventory quantities grouped once per organization.
- Mixed-unit quantities excluded from the batch unit total and marked potential.
- Unknown quantity derived from batch total minus matching-unit inventory.
- Mock-only notification replay keyed by stable job ID.
- Deterministic simulation for seed 42 and replay-safe seeded output.
- Bearer-token protection on internal POST routes.

## Validation

- Eight fixture, replay, cycle, mixed-unit, and safety tests pass locally.
- Docker validation requires Docker in the runtime environment.
- Full-stack validation requires the Core Backend Compose stack with `MOCK_SERVICES=false`.

## Integration boundaries

- Only `supply_chain/` is owned by this PR.
- Notification delivery is always simulated; no external provider is contacted.
- Notification replay state is process-local and can be replaced by approved Core Backend persistence.
- Temporal correction, supersession, and return semantics are outside this contract fix.
