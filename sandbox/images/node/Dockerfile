FROM node:20-bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && apt-get purge -y --auto-remove \
 && rm -rf /var/lib/apt/lists/* /var/cache/apt /usr/bin/apt* /usr/bin/dpkg*

RUN groupadd --system --gid 65534 nobody2 || true \
 && useradd  --system --uid 65534 --gid 65534 --no-create-home --shell /sbin/nologin sandbox || true

ENV NODE_ENV=production \
    NODE_OPTIONS="--max-old-space-size=200" \
    PATH=/usr/local/bin:/usr/bin:/bin

USER 65534:65534
WORKDIR /tmp

CMD ["node", "/tmp/src/main.js"]
