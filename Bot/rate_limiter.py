import asyncio
import time


class DiscordRateLimiter:
    def __init__(self, max_calls: int = 3, per_seconds: float = 2.0):
        self.max_calls = max_calls
        self.per_seconds = per_seconds
        self._lock = asyncio.Lock()
        self._timestamps: list[float] = []

    async def acquire(self):
        async with self._lock:
            while True:
                agora = time.monotonic()
                self._timestamps = [t for t in self._timestamps if agora - t < self.per_seconds]
                if len(self._timestamps) < self.max_calls:
                    self._timestamps.append(agora)
                    return
                espera = self.per_seconds - (agora - self._timestamps[0])
                await asyncio.sleep(max(espera, 0.05))


rate_limiter = DiscordRateLimiter(max_calls=3, per_seconds=2.0)
