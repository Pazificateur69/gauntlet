# Gauntlet

> Secure Remote Code Execution & Online-Judge Platform

A platform that runs untrusted user-submitted code safely — hardened container sandboxing, resource isolation, distributed job execution, live result streaming. Think a self-hosted, security-first HackerRank judge.

---

## Why this exists

Running code you don't control is one of the nastier problems in systems engineering. A misbehaving submission can:

- fork-bomb until the host's PID table is exhausted,
- spin a busy loop and starve every other tenant on the box,
- inflate a tensor until the OOM killer takes a swing at *something* important,
- write to disk until `/` fills,
- exfiltrate environment variables / secrets / source code over the network,
- escape the container if a CVE in the runtime is reachable through an unprivileged syscall.

**Gauntlet treats every submission as hostile by default**, isolates it inside a hardened container, and uses Linux's whole toolbox (`seccomp`, `cgroups`, capability dropping, user-namespaces, optional gVisor) to keep the blast radius down to a single throwaway sandbox.

See [`THREAT_MODEL.md`](./THREAT_MODEL.md) for the full attacker model and mitigation matrix.

---

## Architecture

```
        React + Monaco editor
              │  REST + WebSocket
        ┌─────▼──────────────────┐
        │  api  (Django + DRF)   │  submissions, problems, verdicts, auth
        └─────┬──────────────┬───┘
              │              │  Kafka : submission.created
        PostgreSQL      Redis (Celery broker + rate-limiting)
              │              │
        ┌─────▼──────────────▼─────────┐
        │  runner workers (Celery)     │  for each submission:
        │  ┌────────────────────────┐  │   spawn a hardened Docker sandbox
        │  │   sandbox container    │  │   --network none · --read-only
        │  │   (untrusted code)     │  │   --cap-drop ALL · seccomp
        │  └────────────────────────┘  │   cgroups CPU/mem/pids · timeouts
        └─────┬────────────────────────┘
              │  Kafka : submission.completed
        ┌─────▼──────────────┐
        │  ws-gateway        │ ──► live "Test 4/10 ✓" to the client
        │  (Django Channels) │
        └────────────────────┘
```

### Components

| Service       | Stack                          | Responsibility |
|---------------|--------------------------------|----------------|
| `api`         | Django 5 + DRF + SimpleJWT     | HTTP REST API, auth, problems, submissions, verdicts |
| `runner`      | Celery + Docker SDK            | Executes user code inside a locked-down sandbox container |
| `ws_gateway`  | Django Channels + Kafka consumer | Streams per-test verdicts to connected clients over WebSocket |
| `frontend`    | React + Vite + Monaco          | Editor, problem view, live verdict stream, leaderboard |
| `sandbox/*`   | Per-language Docker images     | One minimal, non-root image per supported language |

### Data model

```
User ──< Submission >── Problem
                 │           │
                 │           └──< TestCase (input, expected, visible/hidden)
                 │
                 └──< Verdict  (per-test result: AC / WA / TLE / MLE / RE)
                 │
                 └──< ExecutionLog (stdout, stderr, runtime, memory, exit)
```

---

## The hardened sandbox (the interesting part)

Every submission runs in a fresh container with these restrictions stacked:

| Layer            | Setting                                  | Defeats |
|------------------|------------------------------------------|---------|
| Network          | `--network none`                          | Data exfiltration, C2, DNS abuse |
| Filesystem       | `--read-only` + tmpfs `/tmp` (size-capped) | Disk-fill, persistence, log tampering |
| Capabilities     | `--cap-drop ALL` + `no-new-privileges`    | Privilege escalation, raw sockets, ptrace |
| Syscalls         | Custom `seccomp` profile (allow-list)     | Kernel-surface attacks, `unshare`, `keyctl`, etc. |
| Process limits   | `--pids-limit 64`                         | Fork bombs |
| Memory           | `--memory 256m --memory-swap 256m`        | Memory bombs / OOM-the-host |
| CPU              | `--cpus 1.0` + CPU-time `ulimit`          | Crypto-mining, infinite loops |
| User             | Non-root (`nobody:nogroup`)               | UID 0 escalation paths |
| Time             | Wall-clock + CPU-time double timeout      | Sleep-then-burn, busy loops |
| (Optional) Runtime | gVisor (`runsc`)                        | Kernel-CVE-based container escape |

See [`services/runner/runner/sandbox.py`](./services/runner/runner/sandbox.py) for the implementation and [`sandbox/seccomp/default.json`](./sandbox/seccomp/default.json) for the syscall allow-list.

---

## What it does

### Free-run mode
Submit a snippet → get stdout, stderr, exit code, wall-time, peak memory.

### Judge mode
Submit a solution to a problem → executed against N test cases → returns:

- `Accepted` — output matches expected on every test
- `Wrong Answer` — output mismatch on at least one test
- `Time Limit Exceeded` — wall or CPU time exceeded
- `Memory Limit Exceeded` — RSS exceeded the cgroup
- `Runtime Error` — non-zero exit, killed by signal, sandbox violation
- `Compilation Error` — for compiled languages

### Live verdict streaming
The client opens a WebSocket on `/ws/submissions/<id>/` and receives per-test events as the runner completes them:

```
{ "event": "compiling" }
{ "event": "test_started",  "index": 1, "of": 10 }
{ "event": "test_finished", "index": 1, "verdict": "AC", "runtime_ms": 42 }
…
{ "event": "completed", "verdict": "ACCEPTED", "score": 100 }
```

### Multi-language
Python first. Architecture is extensible: one Docker image per language under `sandbox/images/`. Adding Node/C++/Go is a Dockerfile + a small entry in `LANGUAGES` config.

### Rate limiting & leaderboard
Per-user submission rate limit via Redis token bucket. Public leaderboard per problem, ranked by best verdict + best runtime.

---

## Repo layout

```
gauntlet/
├── services/
│   ├── api/            # Django + DRF
│   ├── runner/         # Celery workers + sandbox logic
│   └── ws_gateway/     # Django Channels
├── sandbox/
│   ├── images/         # one Dockerfile per language runtime
│   └── seccomp/        # seccomp JSON profiles
├── frontend/           # React + Vite + Monaco
├── deploy/
│   └── k8s/            # scalable runners + NetworkPolicy + PodSecurity
├── .github/workflows/  # ruff + mypy + pytest + docker build
├── docs/
├── THREAT_MODEL.md     # ⭐ attacker model + mitigation matrix
├── docker-compose.yml
└── README.md
```

---

## Getting started

### Prerequisites
- Docker Engine 24+ (Docker Desktop on macOS works)
- `docker compose` plugin
- ~3 GB disk for images + Postgres/Redis/Kafka data

### Run the full stack

```bash
git clone https://github.com/Pazificateur69/gauntlet.git
cd gauntlet
cp .env.example .env

# 1) Build the sandbox runtime images (these are the images user code runs in)
./scripts/build-sandbox-images.sh

# 2) Boot the platform
docker compose up --build

# 3) In another shell, seed a problem + test cases
docker compose exec api python manage.py migrate
docker compose exec api python manage.py seed_demo
```

Services:

| URL                              | What |
|----------------------------------|------|
| http://localhost:5173            | Frontend (Vite dev server) |
| http://localhost:8000/api/       | REST API |
| http://localhost:8000/api/docs/  | OpenAPI / Swagger |
| ws://localhost:8001/ws/          | WebSocket gateway |

### Submit code via the API

```bash
curl -X POST http://localhost:8000/api/submissions/ \
  -H 'Content-Type: application/json' \
  -d '{
    "problem_id": 1,
    "language": "python",
    "source": "print(int(input()) * 2)"
  }'
```

---

## Engineering choices, briefly

- **Why Celery + Docker spawn (not just Kubernetes Jobs)?** Spinning a fresh K8s Pod per submission is ~1–3 s of overhead. `docker run` of a pre-pulled, locked-down image is ~50–150 ms. We keep the K8s deployment for *scaling runners*, not for *isolating individual submissions*.
- **Why Kafka in addition to Redis?** Redis is the Celery broker (work queue, low latency, ack semantics). Kafka is the event bus (`submission.created`, `submission.completed`) consumed by `ws_gateway` — different consumer can replay, can be subscribed to by an analytics service later, decouples lifecycle from delivery.
- **Why Django + DRF over FastAPI?** Auth, admin, migrations, ORM, Channels — all free, all battle-tested. The hot path here is not the HTTP layer; it's the sandbox. Use the boring tool for the boring part.
- **Why a custom seccomp profile vs. Docker's default?** Docker's default still allows ~310 syscalls. We trim to the ~80 actually needed by a Python interpreter — every removed syscall is a removed attack surface (see CVE-2022-0185 / `unshare`, CVE-2022-2588 / `route4`).

---

## Roadmap

- [x] Phase 0 — Monorepo + `docker-compose` (Postgres / Redis / Kafka)
- [x] Phase 1 — `POST /submissions` → Celery → hardened Docker sandbox → verdict in DB
- [x] Phase 2 — Test cases, judge mode, per-test verdicts, Kafka events
- [x] Phase 3 — WebSocket live streaming, React/Monaco frontend, leaderboard
- [x] Phase 4 — Seccomp + gVisor toggle + `THREAT_MODEL.md` + K8s manifests + CI

Future:
- Custom checker programs (for problems where multiple outputs are correct)
- Interactive problems (judge ↔ submission via stdin/stdout)
- WASM-based sandbox backend (alternative to Docker)
- Per-language compile cache (Bazel-style remote cache for binaries)

---

## License

MIT — see [`LICENSE`](./LICENSE).
