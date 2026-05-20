# Minimal Python sandbox image. Goals:
#   - smallest reasonable attack surface
#   - non-root by construction
#   - no package manager, no shell utilities the submission shouldn't need
#   - stable across runs so the seccomp profile keeps working
FROM python:3.11-slim-bookworm

# Drop the package manager + apt history. A submission that escapes into a
# shell still can't `apt-get install` anything useful.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && apt-get purge -y --auto-remove \
 && rm -rf /var/lib/apt/lists/* /var/cache/apt /usr/bin/apt* /usr/bin/dpkg*

# Pre-import the common stdlib pieces so first-run latency is dominated by
# the sandbox spin-up, not by interpreter import cost.
RUN python -c "import os, sys, math, json, itertools, collections, heapq, bisect, re, functools, statistics"

# Non-root, no shell-able account.
RUN groupadd --system --gid 65534 nobody2 || true \
 && useradd  --system --uid 65534 --gid 65534 --no-create-home --shell /sbin/nologin sandbox || true

# Strip Python bytecode caching for /usr to keep the read-only layer immutable.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=random \
    PYTHONIOENCODING=utf-8 \
    PATH=/usr/local/bin:/usr/bin:/bin

USER 65534:65534
WORKDIR /tmp

# Sanity: the entrypoint expects /tmp/src/main.py — which the runner seeds
# via docker cp before container start.
CMD ["python", "/tmp/src/main.py"]
