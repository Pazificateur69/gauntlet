#!/bin/sh
# Match the in-container docker group GID to the host's docker socket GID,
# so the unprivileged worker can talk to /var/run/docker.sock without us
# putting it in root.
set -eu

if [ -S /var/run/docker.sock ]; then
  SOCK_GID="$(stat -c '%g' /var/run/docker.sock)"
  if [ -n "$SOCK_GID" ] && [ "$SOCK_GID" != "0" ]; then
    groupmod -g "$SOCK_GID" docker-host 2>/dev/null || true
  fi
fi

exec "$@"
