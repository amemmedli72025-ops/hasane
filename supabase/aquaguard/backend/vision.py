"""Vətəndaşın göndərdiyi şəklin təhlili.

ANTHROPIC_API_KEY mühit dəyişəni təyin olunubsa, şəkil Claude vision modeli ilə
təhlil edilir. Açar yoxdursa, bildiriş qəbul olunur və operatora yönləndirilir
(saxta "AI nəticəsi" qaytarılmır).
"""
import base64
import json
import os
import re
import urllib.error
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

VALID_TYPES = {"leak", "burst", "flood", "other"}
VALID_URGENCY = {"low", "medium", "high"}

PROMPT = """Sən şəhər su şəbəkəsi üçün dispetçer köməkçisisən. Vətəndaş küçədən şəkil göndərib.
Şəkli təhlil et və YALNIZ bu formatda JSON qaytar, başqa heç nə yazma:
{"type": "leak|burst|flood|other", "urgency": "low|medium|high", "description": "..."}

- type: leak = su sızması, burst = boru partlayışı (güclü fəvvarə), flood = daşqın / su basması, other = digər və ya su problemi görünmür
- urgency: high = təcili ekipaj lazımdır, medium = yoxlama lazımdır, low = kiçik problem və ya problem görünmür
- description: Azərbaycan dilində 1-2 qısa cümlə, şəkildə nə gördüyünü və nə edilməli olduğunu yaz."""

FALLBACK = {
    "type": "other",
    "urgency": "medium",
    "description": "Bildiriş qəbul edildi və operatora göndərildi. Avtomatik şəkil təhlili hazırda aktiv deyil.",
}

SUPPORTED_MEDIA = {"image/jpeg", "image/png", "image/gif", "image/webp"}


def _clean(result):
    t = result.get("type")
    u = result.get("urgency")
    return {
        "type": t if t in VALID_TYPES else "other",
        "urgency": u if u in VALID_URGENCY else "medium",
        "description": str(result.get("description") or FALLBACK["description"])[:400],
    }


def analyze_photo(data: bytes, content_type: str):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key or content_type not in SUPPORTED_MEDIA:
        return dict(FALLBACK)

    body = {
        "model": MODEL,
        "max_tokens": 300,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {
                    "type": "base64",
                    "media_type": content_type,
                    "data": base64.b64encode(data).decode(),
                }},
                {"type": "text", "text": PROMPT},
            ],
        }],
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode(),
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            reply = json.load(resp)
        text = "".join(b.get("text", "") for b in reply.get("content", []))
        match = re.search(r"\{.*\}", text, re.S)
        return _clean(json.loads(match.group(0))) if match else dict(FALLBACK)
    except (urllib.error.URLError, ValueError, KeyError, TimeoutError):
        return dict(FALLBACK)
