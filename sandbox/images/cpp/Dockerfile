# C++ sandbox image: compiles main.cpp at run-time then executes the binary.
# Compilation is itself a possible attack (preprocessor abuse, #include-loops),
# so the same hardening — read-only FS, tmpfs /tmp, no network, dropped caps —
# applies during compile too.
FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ libstdc++-12-dev ca-certificates \
 && apt-get purge -y --auto-remove \
 && rm -rf /var/lib/apt/lists/* /var/cache/apt

RUN groupadd --system --gid 65534 nobody2 || true \
 && useradd  --system --uid 65534 --gid 65534 --no-create-home --shell /sbin/nologin sandbox || true

# Compile+run wrapper. We DON'T use shell features in the runner code itself;
# this script lives inside the image so the runner's CMD is unambiguous.
COPY run-cpp.sh /usr/local/bin/run-cpp.sh
RUN chmod +x /usr/local/bin/run-cpp.sh

USER 65534:65534
WORKDIR /tmp

CMD ["/usr/local/bin/run-cpp.sh"]
