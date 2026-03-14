"""Queue policy normalization and Redis-backed concurrency buckets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import redis.asyncio as aioredis


@dataclass(slots=True)
class RunQueuePolicy:
    queue: str = "default"
    bucket: str | None = None
    concurrency_limit: int = 0
    requeue_delay_seconds: int = 5
    lease_ttl_seconds: int = 900
    auto_resume_on_approval: bool = False
    max_bucket_retries: int = 20
    on_bucket_starvation: str = "wait"  # wait | fail | replan
    on_approval_rejected: str = "block"  # block | fail | replan


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def resolve_run_queue_policy(config: dict[str, Any] | None) -> RunQueuePolicy:
    payload = config if isinstance(config, dict) else {}
    raw_policy = payload.get("queue_policy")
    policy = raw_policy if isinstance(raw_policy, dict) else {}

    queue_name = str(policy.get("queue", "default") or "default").strip().lower()
    if queue_name not in {"high", "default", "low"}:
        queue_name = "default"

    bucket = str(policy.get("bucket", "") or "").strip() or None
    if bucket is None and bool(payload.get("orchestrated")):
        root_id = str(payload.get("work_item_root_id", "") or "").strip()
        if root_id:
            bucket = f"work-item:{root_id}"

    concurrency_limit = max(_as_int(policy.get("concurrency_limit", 0), 0), 0)
    requeue_delay_seconds = max(_as_int(policy.get("requeue_delay_seconds", 5), 5), 1)
    lease_ttl_seconds = max(_as_int(policy.get("lease_ttl_seconds", 900), 900), 30)
    auto_resume = bool(policy.get("auto_resume_on_approval"))

    max_bucket_retries = max(_as_int(policy.get("max_bucket_retries", 20), 20), 1)

    on_bucket_starvation = str(policy.get("on_bucket_starvation", "wait") or "wait").strip().lower()
    if on_bucket_starvation not in {"wait", "fail", "replan"}:
        on_bucket_starvation = "wait"

    on_approval_rejected = str(policy.get("on_approval_rejected", "block") or "block").strip().lower()
    if on_approval_rejected not in {"block", "fail", "replan"}:
        on_approval_rejected = "block"

    return RunQueuePolicy(
        queue=queue_name,
        bucket=bucket,
        concurrency_limit=concurrency_limit,
        requeue_delay_seconds=requeue_delay_seconds,
        lease_ttl_seconds=lease_ttl_seconds,
        auto_resume_on_approval=auto_resume,
        max_bucket_retries=max_bucket_retries,
        on_bucket_starvation=on_bucket_starvation,
        on_approval_rejected=on_approval_rejected,
    )


class RedisConcurrencyBucketManager:
    _ACQUIRE_SCRIPT = """
local lease_key = KEYS[1]
local counter_key = KEYS[2]
local ttl = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
if redis.call('EXISTS', lease_key) == 1 then
  redis.call('EXPIRE', lease_key, ttl)
  redis.call('EXPIRE', counter_key, ttl)
  return 1
end
local current = tonumber(redis.call('GET', counter_key) or '0')
if current >= limit then
  return 0
end
redis.call('SET', lease_key, '1', 'EX', ttl, 'NX')
if redis.call('EXISTS', lease_key) == 0 then
  return 0
end
redis.call('INCR', counter_key)
redis.call('EXPIRE', counter_key, ttl)
return 1
"""

    _RELEASE_SCRIPT = """
local lease_key = KEYS[1]
local counter_key = KEYS[2]
local ttl = tonumber(ARGV[1])
if redis.call('DEL', lease_key) == 0 then
  return 0
end
local current = tonumber(redis.call('GET', counter_key) or '0')
if current <= 1 then
  redis.call('DEL', counter_key)
  return 1
end
redis.call('DECR', counter_key)
redis.call('EXPIRE', counter_key, ttl)
return 1
"""

    def __init__(self, redis_url: str) -> None:
        self.redis_url = redis_url
        self._client: aioredis.Redis | None = None

    async def _client_or_none(self) -> aioredis.Redis | None:
        if self._client is None:
            try:
                self._client = aioredis.from_url(self.redis_url, decode_responses=True)
            except Exception:
                return None
        return self._client

    async def acquire(self, *, run_id: str, policy: RunQueuePolicy) -> bool:
        if not policy.bucket or policy.concurrency_limit <= 0:
            return True
        client = await self._client_or_none()
        if client is None:
            return True
        try:
            lease_key = f"queue-bucket:{policy.bucket}:lease:{run_id}"
            counter_key = f"queue-bucket:{policy.bucket}:count"
            acquired = await client.eval(
                self._ACQUIRE_SCRIPT,
                2,
                lease_key,
                counter_key,
                policy.lease_ttl_seconds,
                policy.concurrency_limit,
            )
            return bool(int(acquired or 0))
        except Exception:
            return True

    async def release(self, *, run_id: str, policy: RunQueuePolicy) -> None:
        if not policy.bucket or policy.concurrency_limit <= 0:
            return
        client = await self._client_or_none()
        if client is None:
            return
        try:
            lease_key = f"queue-bucket:{policy.bucket}:lease:{run_id}"
            counter_key = f"queue-bucket:{policy.bucket}:count"
            await client.eval(
                self._RELEASE_SCRIPT,
                2,
                lease_key,
                counter_key,
                policy.lease_ttl_seconds,
            )
        except Exception:
            return

    async def increment_starvation_counter(self, run_id: str) -> int:
        """Increment and return bucket starvation attempt count for a run."""
        client = await self._client_or_none()
        if client is None:
            return 0
        try:
            key = f"bucket-starvation:{run_id}:attempts"
            count = await client.incr(key)
            await client.expire(key, 3600)
            return int(count)
        except Exception:
            return 0

    async def reset_starvation_counter(self, run_id: str) -> None:
        """Reset bucket starvation counter after successful acquisition."""
        client = await self._client_or_none()
        if client is None:
            return
        try:
            key = f"bucket-starvation:{run_id}:attempts"
            await client.delete(key)
        except Exception:
            return

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None
