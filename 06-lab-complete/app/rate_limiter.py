"""
Rate limiting (tiêu chí 7) — sliding window 60 giây bằng Redis sorted set.

Mỗi request được lưu thành một phần tử, score là thời điểm gọi.
State nằm trong Redis nên mọi worker / instance dùng chung và còn sau khi restart.
"""
import hashlib
import math
import time
import uuid

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

WINDOW_SECONDS = 60

# Chạy bằng Lua để "đếm rồi mới thêm" là một thao tác nguyên tử:
# nhiều worker gọi cùng lúc cũng không vượt được giới hạn.
# Trả về -1 nếu cho phép, ngược lại trả timestamp của request cũ nhất trong cửa sổ.
SLIDING_WINDOW = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1] - ARGV[2])
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[3]) then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return oldest[2] or ARGV[1]
end
redis.call('ZADD', KEYS[1], ARGV[1], ARGV[4])
redis.call('EXPIRE', KEYS[1], ARGV[2])
return -1
"""


def check_rate_limit(key: str) -> None:
    """Vượt RATE_LIMIT_PER_MINUTE → 429 kèm header Retry-After."""
    now = time.time()
    # Không lưu API key thô vào Redis
    redis_key = "ratelimit:" + hashlib.sha256(key.encode()).hexdigest()[:16]
    result = r.eval(
        SLIDING_WINDOW, 1, redis_key,
        now, WINDOW_SECONDS, settings.rate_limit_per_minute, uuid.uuid4().hex,
    )
    if result == -1:
        return

    retry_after = max(1, math.ceil(float(result) + WINDOW_SECONDS - now))
    raise HTTPException(
        status_code=429,
        detail="Rate limit exceeded",
        headers={"Retry-After": str(retry_after)},
    )
