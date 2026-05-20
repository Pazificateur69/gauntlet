# Architecture deep-dive

This complements the top-level [`README.md`](../README.md) and [`THREAT_MODEL.md`](../THREAT_MODEL.md) with the *request-lifecycle* view of the platform.

## A submission, end to end

```
 Browser                api (Django + DRF)         Redis              runner (Celery worker)             Docker daemon          Postgres        Kafka            ws_gateway (Channels)        Browser
   │                          │                      │                          │                            │                      │              │                       │                          │
   │ POST /api/submissions/   │                      │                          │                            │                      │              │                       │                          │
   │─────────────────────────►│                      │                          │                            │                      │              │                       │                          │
   │                          │  TokenBucket.consume │                          │                            │                      │              │                       │                          │
   │                          │─────────────────────►│ (Lua, atomic)            │                            │                      │              │                       │                          │
   │                          │  Submission.objects.create()                   │                            │                      │              │                       │                          │
   │                          │──────────────────────────────────────────────────────────────────────────────────────────────────►│              │                       │                          │
   │                          │  events.publish("submission.created", ...)                                  │                      │              │                       │                          │
   │                          │────────────────────────────────────────────────────────────────────────────────────────────────────────────────►│                       │                          │
   │                          │  celery_app.send_task("runner.execute_submission", queue="runner")                                  │              │                       │                          │
   │                          │─────────────────────►│ ── broker enqueue ──►    │                            │                      │              │                       │                          │
   │ 201 Created (submission) │                      │                          │                            │                      │              │                       │                          │
   │◄─────────────────────────│                      │                          │                            │                      │              │                       │                          │
   │                          │                      │                          │ task picked up             │                      │              │                       │                          │
   │                          │                      │                          │ judge(submission):         │                      │              │                       │                          │
   │                          │                      │                          │   for each test case:      │                      │              │                       │                          │
   │                          │                      │                          │     sandbox.run(...)       │                      │              │                       │                          │
   │                          │                      │                          │──── docker create ────────►│                      │              │                       │                          │
   │                          │                      │                          │ ◄── seed source via put_archive ─┐               │              │                       │                          │
   │                          │                      │                          │──── docker start ─────────►│                      │              │                       │                          │
   │                          │                      │                          │ ◄── stdin via attach_socket ──┘                  │              │                       │                          │
   │                          │                      │                          │──── docker wait (wall-clock budget) ─────────────►│              │                       │                          │
   │                          │                      │                          │ ◄── exit + OOM flag + logs ──────────────────────┘              │                       │                          │
   │                          │                      │                          │     write Verdict + ExecutionLog                                │                       │                          │
   │                          │                      │                          │──────────────────────────────────────────────────►│             │                       │                          │
   │                          │                      │                          │     emit("test_finished", ...)                                  │                       │                          │
   │                          │                      │                          │─────────────────────────────────────────────────────────────────►                       │                          │
   │ open ws /ws/submissions/<id>/                  │                          │                            │                      │              │                       │                          │
   │─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────►│                          │
   │                          │                      │                          │                            │                      │              │  KafkaConsumer iter   │ AsyncJsonWebsocketConsumer
   │                          │                      │                          │                            │                      │              │──────────────────────►│  send_json(event) ──────►│
   │                          │                      │                          │     emit("completed", verdict, score)                            │                       │                          │
   │                          │                      │                          │─────────────────────────────────────────────────────────────────►│──────────────────────►│──────────────────────────►│
```

### Why two message buses?

| Concern               | Redis (Celery broker)             | Kafka (event bus)                 |
|-----------------------|-----------------------------------|-----------------------------------|
| Delivery semantics    | At-least-once, with ack/nack      | At-least-once, with offset commit |
| Consumers             | Exactly one (a runner)            | Many (ws_gateway, future analytics) |
| Replay                | No (work queue semantics)         | Yes — a ws_gateway can rejoin     |
| Latency               | <1 ms typical                     | ~5–20 ms                          |

In short: Redis is a *work queue*, Kafka is a *fact log*.

## Why one container per submission (not a long-lived runner)

A persistent interpreter that runs every submission is *much* faster, but:

- it ties consecutive submissions together — a memory leak in submission #1 leaks into #2,
- a single OOM kills the runner along with every queued submission,
- seccomp can't easily be "tightened" mid-process,
- you'd need to scrub `/tmp`, kill background threads, reset every env var between submissions.

Spinning a fresh container is ~50–150 ms. That's the price of *true* isolation.

## The runner is "outside" the sandbox

The runner is itself a containerized Python process. It does not run the user's code; it *orchestrates* a separate container that does. This means a sandbox escape lands the attacker not on the host but inside the runner container, which is *also* hardened (`cap-drop`, non-root, read-only `/`).

```
host
└── runner container         ← orchestrator, talks to docker daemon
    │  (no submission code runs here)
    │
    └── sandbox container    ← user code runs here, fully locked down
```

## Scaling

- **api**: stateless Django; scale horizontally behind a load balancer.
- **runner**: stateless Celery worker; HorizontalPodAutoscaler on CPU or on broker queue depth.
- **ws_gateway**: stateless Channels; sticky-session is *not* required because the Redis channel layer fans out across replicas.
- **Postgres**: single primary; read replicas optional for the leaderboard endpoint.
- **Kafka**: single broker for dev; 3+ brokers in real deployments.
- **Redis**: single instance for dev; cluster mode in real deployments.

## Local development

```bash
make sandbox-images   # build the per-language runtime images once
make up               # boot the full stack
make seed             # insert demo problems
make logs             # tail logs from all services
```

Tests are in two places:
- `services/api/tests/` — HTTP-level coverage of the submission flow.
- `services/runner/tests/` — Docker-level coverage of the sandbox itself (fork bombs, network egress, OOM, etc.).
