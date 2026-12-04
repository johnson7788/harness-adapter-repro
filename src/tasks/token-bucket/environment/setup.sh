#!/bin/bash
set -e
mkdir -p /app
cat > /app/ratelimit.py <<'PYEOF'
class Bucket:
    def __init__(self, rate: float, burst: int):
        self.rate = rate
        self.burst = burst
        self.tokens = float(burst)
        self.last = 0.0

    def allow(self, now: float) -> bool:
        if self.last == 0.0:
            self.last = now
        self.tokens = self.tokens + (now - self.last) * self.rate
        self.last = now
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False
PYEOF
echo setup-ok
