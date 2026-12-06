# Controlled local deployment

## Windows local development and demonstration

For the normal developer/demo session, use the guarded host-process launcher in
[SETUP_GUIDE.md](../deliverables/SETUP_GUIDE.md):

```powershell
& D:\EDITH\scripts\start-local-demo.ps1
```

It uses the existing `agentx-test-db` container and starts only the host FastAPI
and Vite processes. It refuses database URLs other than the exact isolated
`agentx_test@127.0.0.1:5433` target, validates DB identity and matching Supabase
public configuration without printing values, and does not migrate or create
data infrastructure. Continuous worker startup is deliberately excluded because
the shared test database may contain historical work. Stop only launcher-owned
processes with:

```powershell
& D:\EDITH\scripts\stop-local-demo.ps1
```

The launcher reuses only healthy processes previously started and recorded by
itself. An untracked listener on either application port causes a safe stop;
the launcher will not attach to an app with unknown process-only feature gates
or create a duplicate.

The local frontend URL is `http://127.0.0.1:5173`; API docs are
`http://127.0.0.1:8001/docs`. This is not the container candidate described
below.

The local launcher uses `AGENTX_LOCAL_TEST_DATABASE_URL` via an approved
process-local secret mechanism, or prompts for it using hidden input if absent.
It maps that value to the backend child's `DATABASE_URL` only after confirming
the exact local target and restores the calling PowerShell process environment
on exit. This separate variable prevents the remote `DATABASE_URL` in an
existing backend `.env` from being used or overwritten. The value is never
printed or accepted as a command-line argument.

The launcher defaults sandbox workflows, knowledge chat, semantic review,
document deletion and provider reads off. `-EnableSandboxDemo` and
`-EnableKnowledgeDemo` are process-only controlled-demo switches; approval
remains mandatory and the worker is never auto-started. Knowledge transmission
still requires the UI's explicit consent. Never enable live provider reads
without existing authorization/grants. Do not edit `.env` files as part of
startup.

From Windows PowerShell run `& D:\EDITH\scripts\deployment-smoke-test.ps1` to
exercise the disposable deployment. The script selects an independent Compose file
and a random project name. Each invocation builds the workspace images, creates a
private network and data volume, and generates temporary credentials. Its database
has no published port. Initialization checks the run-specific PostgreSQL cluster
name, database, user, configured target and negotiated TLS before creating pgvector,
running Alembic and setting up LangGraph. It submits synthetic sandbox workflows
through the application services, checks persisted approvals and outcomes before and
after a supervised worker restart, and tests the frontend proxy and security headers.
Cleanup removes the disposable project's services and volume. Image build caches
may remain. The self-signed certificate exercises encrypted transport. Public TLS
identity verification and live Supabase sign-in require separate validation.

This is a **local preparation**, not a verified public deployment or a claim of
production readiness. The application still has unresolved security, recovery,
provider and operational gates; keep experimental capabilities disabled until
they are reviewed. No service or migration starts just because these files exist.

## What the configuration does

- Builds a non-root Python 3.13 backend image and a non-root nginx frontend
  image. The frontend proxies `/api/` to the backend; the browser does not need
  database credentials or provider service-role credentials.
- Binds the backend to `127.0.0.1:8001` and frontend to `127.0.0.1:8080` on
  the Docker host. It does not configure public TLS or an internet-facing proxy.
- Starts the worker only when the `sandbox` Compose profile is explicitly
  selected. The worker is a separate process and is not a FastAPI background
  task. It requires sandbox mode to be explicitly enabled and receives the
  database URL, not the API's provider credentials.
- Uses backend liveness for the Compose health check; it does **not** prove
  PostgreSQL, Gemini, Supabase Auth, Storage or the worker is healthy.
- The frontend proxy denies framing and sets `nosniff` and a no-referrer policy.
  These headers do not replace a reviewed Content Security Policy or TLS.
- Runs no Alembic migration or LangGraph checkpoint initialization at startup.
- The frontend image includes the application-wide Light, Dark and System
  Default theme system in the same Vite production bundle. The local launcher
  serves this same frontend source through Vite.

## Critical database target boundary

Compose deliberately overrides `DATABASE_URL` with the process variable
`AGENTX_DEPLOY_DATABASE_URL`, which defaults to an empty value. Therefore a
remote URL already present in `backend/.env` is **not** silently used. Do not
set this variable to either existing remote database for testing. The container
uses `APP_ENV=production`, so the existing database code requests PostgreSQL
TLS (`sslmode=require`). Certificate and host verification require separate
deployment review; `sslmode=require` must not be treated as full identity
verification. The guarded test URL at host
`127.0.0.1:5433` is **not** the container's loopback address, and the existing
`APP_ENV=test` guard deliberately refuses other addresses. Do not work around
that guard. A disposable PostgreSQL/pgvector instance with TLS and an explicitly
reviewed target is required to test this Compose setup with a database.

Before using a database, independently verify its host, database identity and
permissions without printing its connection string. Never run migrations or
worker execution against an unintended database. A worker configured against a
database can process eligible sandbox jobs there; profile selection is not an
ownership or target guard. Keep `AGENTX_SANDBOX_WORKFLOWS_ENABLED` unset or
`false` until that database is known to be disposable and the feature is
approved for that environment.

## Local configuration and validation

Docker Engine and Docker Compose v2 must be installed. The backend expects an
existing `backend/.env` file; populate it locally from its example if necessary,
without overwriting an existing file. Actual `.env` files are excluded from the
image build contexts. Supply only the **public** Supabase project URL and
publishable/anon key as frontend build variables; Vite embeds `VITE_` variables
in browser code. Never place the service-role key, Gemini key, database URL or
other privileged credentials in frontend variables or Docker build arguments.

From `D:\EDITH` in PowerShell, after configuring the public frontend variables
without printing them, validate the Compose file without rendering environment
values:

```powershell
docker compose config --quiet
```

When the target, credentials and feature flags have been reviewed, the following
starts the local frontend and backend. It does not initialize the database:

```powershell
docker compose up --build -d backend frontend
```

Open `http://localhost:8080`. `http://localhost:8001/api/v1/health` is backend
liveness; the database health endpoint performs a separate query. Inspect only
sanitized logs. Do not run `docker compose config` without `--quiet` where its
rendered output could expose environment values. Stopping this project without
deleting volumes uses `docker compose stop`; this configuration does not create
database volumes. Do not use `down -v` against user data.

For a separately reviewed **disposable** target only, the explicit worker
profile can be enabled after enabling sandbox mode for both API and worker:

```powershell
$env:AGENTX_SANDBOX_WORKFLOWS_ENABLED = 'true'
docker compose --profile sandbox up -d backend worker
```

An operator must supervise the worker, inspect failed jobs and verify that
checkpoint tables have been initialized through an approved process. The
provided `scripts.init_test_checkpoints` script intentionally accepts only the
existing guarded host-local test target; it is not a production or container
checkpoint initializer. No general production checkpoint bootstrap is supplied.

## Migrations, backups and restoration

Review the Alembic head, target identity, current revision and offline upgrade
SQL before any migration. A migration must be a separate, operator-controlled
action, with a tested backup and explicit authorization for the target. Never
stamp blindly or run migrations on startup. Stop incompatible old workers before
applying schema changes. This preparation was not used to apply any migration.

A backup plan must capture the application schemas **and** the separate
`agentx_checkpoints` schema at a transaction-consistent point, as well as private
Storage objects and the configuration needed to restore access. Test restoration
into an isolated database and private bucket, check Alembic revision and workflow
recovery, and record the recovery point. Use an encrypted backup destination and
least-privilege, separately managed credentials. Do not put passwords on command
lines or in backups. Restoration must not overwrite existing remote data; it
requires a separately authorized, verified destination. Backup/restore has not
been executed or verified by this configuration.

## Remaining deployment gates

The Compose files are not a production deployment. Before public exposure,
complete authorization and isolation testing, safe checkpoint cleanup and
reconciliation, worker monitoring and supervision, secret-management and
rotation, TLS and reverse-proxy review, dependency auditing, RAG evaluation,
provider verification, and a tested disaster-recovery procedure. The API now provides dependency readiness and observed worker database-session presence; this is not a responsiveness guarantee or fleet metrics system. The
proxy upload ceiling is 11 MiB and must be reviewed alongside configured backend
upload limits. Never enable real provider mutations merely to test deployment.


## Historical controlled-backend verification

See [the consolidated operational acceptance report](../deliverables/BACKEND_OPERATIONAL_ACCEPTANCE.md) for backend build/test evidence and its remaining checklist. Earlier Docker image builds used temporary tags and were cleaned up without touching existing containers, volumes or test data; those logs predate the final theme system and do not verify its current container bundle. No Docker CLI was available during this preparation run, so no new image or container was created. Do not start the full disposable smoke worker against existing history; its isolated harness is separate from the local launcher and uses only its fresh disposable queue.

A continuous worker reserves one extra PostgreSQL connection for its presence marker. Account for API, worker, checkpoint and migration sessions when sizing Supabase pool limits. Marker presence only means the session holds the marker; it cannot establish responsiveness or progress. Scoped --once workers intentionally do not advertise global availability. The authenticated queue exposes retry/expiry information; terminal and uncertain operations require review instead of uncontrolled replay. No migration or checkpoint setup runs on application startup.

## Retained container runtime evidence and current gap

The prior disposable smoke evidence was captured before the application-wide
theme change. It verified a fresh project-owned internal TLS database,
migrations through `20261204_02`, pgvector (0.8.7 in the PG16 test image),
checkpoint setup, database health, frontend assets/security headers,
unauthenticated rejection, exact approved synthetic outcomes, backend restart,
supervised disposable-worker restart and fresh post-restart work. It does not
certify the currently themed frontend image or signed-in Auth in a container.
The updated frontend source and native build contain the theme system, but a
fresh Docker rebuild/runtime check is pending because Docker CLI was unavailable
in the latest preparation environment. See
[current release evidence](../deliverables/RELEASE_ACCEPTANCE.md).

Run from Windows PowerShell with Docker available:

```powershell
Set-Location D:\EDITH
.\scripts\deployment-smoke-test.ps1
```

The script supplies fresh credentials only to its private Compose environment and validates connected cluster/user/database/TLS before initialization. It does not source backend/.env, publish a port, contact Supabase or claim live Auth/provider acceptance. It initializes only a fresh disposable database; a normal application startup still never migrates or initializes checkpoints. It starts a disposable supervised worker on its fresh synthetic queue, never a worker against existing history. Keep this distinction when choosing operational commands. For normal shutdown, use docker compose stop; never copy disposable down/volume cleanup to the regular project.

Authenticated frontend image operation additionally needs the matching public Supabase URL and publishable key at build time. The smoke deliberately omits them. No privileged key may be injected into browser builds. Actual public HTTPS/certificate verification, production secret rotation/restore drills and wider security/abuse acceptance remain separately gated. Base image tags are mutable; a reproducible/public release needs a reviewed pin/update policy, not an inference from a single build.
