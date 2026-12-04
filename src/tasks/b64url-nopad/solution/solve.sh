#!/bin/bash
set -e
cat > /app/enckit.py <<'PYEOF'
import base64


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")
PYEOF
