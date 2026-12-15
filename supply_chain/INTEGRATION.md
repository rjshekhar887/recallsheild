# Supply Chain Engine — Integration Handover

## Contract status

The service implements the shared request and response shapes for the four Member 3 internal endpoints. Shared fixture payloads are stored in `tests/fixtures/` for local compatibility checks.

## Implemented

- Strict Pydantic models for graph, trace, notification, and simulation contracts.
- Duplicate transaction ID suppression in graph output.
- Unknown sender and recipient node representation.
- Batch-canonical trace using the batch UUID and graph reachability.
- Inventory UUID deduplication with conflict validation and batch-total overage rejection.
- Evidence-based location classification; quantity share is not used as uncertainty evidence.
- Inventory quantities grouped once per organization after UUID validation.
- Mixed-unit quantities excluded from the batch unit total and marked potential.
- Unknown quantity derived from batch total minus matching-unit inventory, or left null for unknown totals or mixed-unit uncertainty.
- Mock-only notification replay keyed by stable job ID.
- Deterministic simulation for seed 42 and replay-safe seeded output.
- Bearer-token protection on internal POST routes.

## Validation

- Fourteen fixture, replay, conflict, quantity, cycle, mixed-unit, unknown-total, and safety tests pass locally.
- Live HTTP validation with `DEMO_MODE=true` and `MOCK_SERVICES=false` passed graph/build, recalls/trace, notifications/dispatch, and simulations/run. The notification remains simulated by contract.
- Docker validation requires Docker in the runtime environment.
- Full-stack validation requires the Core Backend Compose stack with `MOCK_SERVICES=false`.

## Integration boundaries

- Only `supply_chain/` is owned by this PR.
- Notification delivery is always simulated; no external provider is contacted.
- Notification replay state is process-local and can be replaced by approved Core Backend persistence.
- Temporal correction, supersession, and return semantics are outside this contract fix.

## Potential-holding evidence dependency

The authoritative demo fixture has reachable, matching inventory and transaction evidence for the 400-pack, 100-pack, and 450-pack holdings. It does not contain a field or provenance distinction that identifies exactly 100 packs as potential. The 100-pack result was previously produced by a quantity-share heuristic (10% or less of the batch), which is not contract evidence and has been removed. Member 1 coordination is required to add an agreed uncertain classification or supporting evidence field/reference to the shared fixture and contract before a 100-potential/850-confirmed demo can be reproduced without hardcoded assumptions.
