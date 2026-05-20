"""Redis token-bucket rate limiter for submissions.

DRF's built-in throttling is fine for HTTP-shape rate limiting, but for the
'one submission every 5 seconds, burst 5' rule we want a real token bucket
shared across api instances. This module implements it via a single-shot
Lua script, atomic on the Redis side."""
from __future__ import annotations

import time
from dataclasses import dataclass

import redis
from django.conf import settings


_BUCKET_LUA = """
local key      = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill   = tonumber(ARGV[2])  -- tokens per second
local now      = tonumber(ARGV[3])  -- unix seconds, float
local cost     = tonumber(ARGV[4])

local data = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(data[1])
local ts     = tonumber(data[2])

if tokens == nil then
  tokens = capacity
  ts = now
end

local delta = math.max(0, now - ts)
tokens = math.min(capacity, tokens + delta * refill)

local allowed = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
end

redis.call('HMSET', key, 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', key, math.ceil(capacity / refill) + 60)

return {allowed, tokens}
"""


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    tokens_remaining: float


class TokenBucket:
    """One bucket per (key). Capacity = burst size. Refill = steady-state rate."""

    def __init__(
        self,
        *,
        capacity: int = 5,
        refill_per_second: float = 0.2,  # 1 token every 5 s → 12/min sustained
    ) -> None:
        self._capacity = capacity
        self._refill = refill_per_second
        self._client = redis.Redis.from_url(settings.REDIS_URL)
        self._script = self._client.register_script(_BUCKET_LUA)

    def consume(self, key: str, cost: int = 1) -> RateLimitDecision:
        now = time.time()
        allowed, tokens_left = self._script(
            keys=[f"gauntlet:rl:{key}"],
            args=[self._capacity, self._refill, now, cost],
        )
        return RateLimitDecision(allowed=bool(int(allowed)), tokens_remaining=float(tokens_left))
