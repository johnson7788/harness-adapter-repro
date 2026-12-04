#!/bin/bash
set -e
cat > /app/validkit.py <<'PYEOF'
import re

PAT = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")


def is_email(s: str) -> bool:
    if s.count("@") != 1 or len(s) > 254:
        return False
    return bool(PAT.match(s))
PYEOF
