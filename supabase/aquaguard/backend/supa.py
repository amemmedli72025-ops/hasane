"""Supabase ilə əlaqə (yalnız serverdə, secret açarla).

Mühit dəyişənləri:
  SUPABASE_URL          https://xxxx.supabase.co
  SUPABASE_SECRET_KEY   sb_secret_...  (və ya köhnə service_role açarı)
  SUPABASE_PUBLISHABLE_KEY  sb_publishable_... (və ya köhnə anon açarı) — admin paneli üçün
"""
import json
import urllib.parse
import os
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

BUCKET = "report-photos"


def _url():
    return (os.environ.get("SUPABASE_URL") or "").rstrip("/")


def _secret():
    return os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""


def public_key():
    return os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY") or ""


def enabled():
    return bool(_url() and _secret())


def _headers(extra=None):
    key = _secret()
    h = {"apikey": key}
    # Yeni sb_secret_ açarları JWT deyil: yalnız apikey başlığında göndərilir.
    # Köhnə service_role açarı JWT-dir, onu Authorization-da da göndəririk.
    if not key.startswith("sb_"):
        h["Authorization"] = "Bearer " + key
    if extra:
        h.update(extra)
    return h


def _request(method, path, data=None, headers=None):
    req = urllib.request.Request(_url() + path, data=data, headers=_headers(headers), method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else None


def upload_photo(data: bytes, content_type: str) -> str:
    ext = {"image/png": "png", "image/webp": "webp", "image/gif": "gif"}.get(content_type, "jpg")
    path = f"{datetime.now(timezone.utc):%Y/%m/%d}/{uuid.uuid4().hex}.{ext}"
    _request("POST", f"/storage/v1/object/{BUCKET}/{path}", data=data,
             headers={"Content-Type": content_type or "image/jpeg", "x-upsert": "false"})
    return path


def insert_report(row: dict) -> dict:
    out = _request("POST", "/rest/v1/reports", data=json.dumps(row).encode(),
                   headers={"Content-Type": "application/json", "Prefer": "return=representation"})
    return out[0] if isinstance(out, list) and out else {}


def save_report(photo: bytes, content_type: str, analysis: dict, note=None, lat=None, lng=None):
    """Şəkli Storage-a, bildirişi cədvələ yazır. Uğursuz olarsa None qaytarır."""
    if not enabled():
        return None
    try:
        path = upload_photo(photo, content_type)
        row = insert_report({
            "type": analysis["type"],
            "urgency": analysis["urgency"],
            "description": analysis["description"],
            "note": note,
            "lat": lat,
            "lng": lng,
            "photo_path": path,
        })
        return row.get("id")
    except (urllib.error.URLError, ValueError, KeyError, TimeoutError) as err:
        print("Supabase xətası:", err)
        return None


def list_announcements(limit=50):
    """Hazırda qüvvədə olan elanlar (ən yenisi birinci)."""
    if not enabled():
        return []
    now = datetime.now(timezone.utc).isoformat()
    q = urllib.parse.urlencode({
        "select": "id,created_at,title,message,level,area_name,lat,lng,radius_m,starts_at,ends_at",
        "active": "eq.true",
        "starts_at": f"lte.{now}",
        "or": f"(ends_at.is.null,ends_at.gt.{now})",
        "order": "created_at.desc",
        "limit": str(limit),
    })
    try:
        return _request("GET", "/rest/v1/announcements?" + q) or []
    except (urllib.error.URLError, ValueError, TimeoutError) as err:
        print("Supabase elan xətası:", err)
        return []
