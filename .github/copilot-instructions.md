# LinkHub Project Guidelines

## Execution policy

- Keep the user's overall project goal active throughout the conversation. A request to continue means continue implementation, not provide a status report.
- Maintain and continuously audit the full requirements backlog from the project brief. Do not artificially divide the project into feature-sized batches or milestones and stop/report after completing one; keep moving through all unresolved requirements.
- A passing test suite, clean lint, successful build, Docker health, completed feature, milestone, or checkpoint is an intermediate result only. Never treat any one of these as project completion or a reason to pause.
- After validating a change, immediately continue with the next unresolved requirement without waiting for another user prompt. Preserve unfinished goals and context when switching between implementation areas.
- Do not ask for confirmation between tasks when reasonable defaults and existing project patterns are sufficient.
- Do not create commits, push changes, or alter history unless the user explicitly requests it.
- If an external dependency blocks one requirement, record the exact blocker and continue implementing every other requirement that does not depend on it. Revisit the blocked requirement when the dependency becomes available; one blocked feature is never a reason to stop the project.
- Do not end a response with a completion/status report while implementable requirements remain. Report progress only as an interim update while continuing. A final response is appropriate only when the full backlog is complete or every remaining requirement is genuinely externally blocked.

## Architecture

Preserve the existing Clean Architecture boundaries:

- `backend/app/presentation`: API routers, request validation, and response mapping.
- `backend/app/application`: use cases and business orchestration.
- `backend/app/infrastructure`: PostgreSQL, Redis, Celery, email, and repository implementations.
- `frontend/src`: typed React feature pages and shared API/session components.

Reuse existing repositories, services, DTOs, dependency injection, authorization helpers, and error conventions before adding new abstractions. Keep organization and user data tenant-isolated.

## Validation

As implementation continues, add or update focused tests for changed behavior and run the relevant backend/frontend tests and type/lint checks. Validation is a continuous quality gate, not a phase boundary or stopping condition. Run broader suites as needed, and continue through the backlog after they pass.

Use the project commands documented in [README.md](../README.md). Do not use successful validation as a reason to stop.
