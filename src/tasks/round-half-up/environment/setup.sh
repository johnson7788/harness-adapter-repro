#!/bin/bash
set -e
mkdir -p /app
cat > /app/money.py <<'PYEOF'
from decimal import Decimal, ROUND_HALF_UP


def round_half_up(x: float, n: int = 2) -> float:
    q = Decimal(1).scaleb(-n)
    return round(x, n)
PYEOF
echo setup-ok
