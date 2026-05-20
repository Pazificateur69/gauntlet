#!/bin/sh
# Compile then run. Sandbox limits are imposed by docker, not by this script.
set -eu

cd /tmp
if [ ! -f src/main.cpp ]; then
  echo "no source" >&2
  exit 2
fi

# Compile with -O2 (judging is about correctness on small inputs, not micro-opt).
# Disable network features at link time by using static where possible.
if ! g++ -O2 -std=c++20 -static-libstdc++ -static-libgcc \
        -o /tmp/main src/main.cpp 2> /tmp/compile.err; then
  cat /tmp/compile.err >&2
  exit 1
fi

exec /tmp/main
