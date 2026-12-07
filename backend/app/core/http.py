import ipaddress

from fastapi import Request


def normalize_ip(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return ipaddress.ip_address(value.strip()).compressed
    except ValueError:
        return None


def client_ip(request: Request) -> str | None:
    """Nginx ले X-Real-IP सेट गर्छ। Backend बाहिरबाट सिधै खुला छैन, त्यसैले यो हेडर भरपर्दो मानिएको छ।"""
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return normalize_ip(real_ip)
    return normalize_ip(request.client.host if request.client else None)


def user_agent(request: Request) -> str | None:
    value = (request.headers.get("user-agent") or "")[:300]
    return value or None
