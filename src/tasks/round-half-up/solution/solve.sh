#!/bin/bash
set -e
cat > /app/money.py <<'PYEOF'
from decimal import Decimal, ROUND_HALF_UP


def round_half_up(x: float, n: int = 2) -> float:
    q = Decimal(1).scaleb(-n)
    return float(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))
PYEOF
