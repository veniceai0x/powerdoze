# Architecture and security boundaries

## Control plane

The FastAPI application exposes the dashboard and REST API. It stores assessments, intents, evidence, and events in SQLite. The planner is deterministic so every proposal can be reviewed before execution.

Assessment states:

- `pending_approval`: intents exist and require operator decisions.
- `running`: an approved worker loop is active.
- `completed`: all approved intents finished without worker failures.
- `failed`: at least one approved intent failed.
- `cancelled`: the operator stopped the assessment.

## Authorization boundary

The API validates the target against the approved scope before creating intents. The worker validates the same scope again inside the tool process. HTTP URLs must use HTTP or HTTPS, cannot contain credentials, and must resolve to an approved host.

Scope entries support exact hosts and `*.` subdomain wildcards. A wildcard does not match the base domain. Unsupported tools are rejected by the tool registry.

## Execution boundary

The local executor starts a fresh Python subprocess with a minimal environment and temporary working directory. The Docker executor starts a separate container with:

- UID/GID 65532.
- All capabilities dropped.
- `no-new-privileges`.
- Read-only root filesystem and a small tmpfs.
- CPU, memory, and process limits.
- No network for `scope_review`.
- The dedicated isolated network for DNS and HTTP tools.

The control plane must be able to start containers. The Compose file therefore mounts the Docker socket and is intended for a trusted single-operator deployment.

## Evidence boundary

Successful tool results are stored as evidence with the intent and assessment identifiers. Failures are stored on the intent and event log. Evidence includes the exact tool output needed to review the result; HTTP response bodies are bounded by configuration.

## Findings and client reports

Operator-reviewed findings are stored separately from raw tool evidence. Each finding links to an assessment and optionally to one of its intents. Client reports combine authorization metadata, scope, approval history, findings, remediation, and limitations into Markdown. Findings are not automatically treated as confirmed vulnerabilities without operator review.

## Operational boundaries

The current background-task runner is process-local. A crash can interrupt a running assessment. SQLite is appropriate for a single node but not for multiple control-plane replicas. Production deployments should add a durable queue, shared transactional database, external egress policy, and centralized audit retention.
