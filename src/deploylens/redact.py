"""Best-effort masking for derived evidence; not a general-purpose DLP system."""

import re

MASK = "<redacted>"
_PEM = re.compile(r"-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----", re.S)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_PAIR = re.compile(
    r"""(?ix)(["']?\b(?:password|passwd|pwd|token|secret|api[_-]?key|access[_-]?key|
    client[_-]?secret|authorization)\b["']?\s*[:=]\s*)
    (?:"[^"\n]*"|'[^'\n]*'|[^\s,;&}\]]+)"""
)
_URL = re.compile(r"(\b[a-zA-Z][a-zA-Z0-9+.-]*://)[^\s/@]+:[^\s/@]+@")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_AWS = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")


def redact(value: str) -> str:
    value = _PEM.sub(MASK, value)
    value = _BEARER.sub("Bearer " + MASK, value)
    value = _PAIR.sub(lambda match: match[1] + '"' + MASK + '"', value)
    value = _URL.sub(lambda match: match[1] + MASK + "@", value)
    value = _JWT.sub(MASK, value)
    return _AWS.sub(MASK, value)


def excerpt(value: str, limit: int = 1600) -> str:
    """Mask before truncating so a truncated credential is not accidentally exposed."""
    clean = redact(value)
    return clean if len(clean) <= limit else clean[:limit] + " … [truncated]"
