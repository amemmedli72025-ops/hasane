from datetime import datetime

from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from data import SENSORS
from ai import analyze_all
from vision import analyze_photo
import supa

app = FastAPI(title="AquaGuard AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "AquaGuard AI"}


@app.get("/api/sensors")
def sensors():
    """Xəritə üçün: hər küçənin cari vəziyyəti (AI-ın nəticəsi)."""
    return analyze_all()


@app.get("/api/alerts")
def alerts():
    """Bildirişlər paneli üçün: yalnız problem olan küçələr."""
    result = []
    for s in analyze_all():
        if s["issue"] == "none":
            continue
        when = datetime.fromisoformat(s["alert_time"]).strftime("%H:%M")
        if s["risk"] == "high":
            action = "Ekipaj göndərilməlidir."
        else:
            action = "Əlavə yoxlama tövsiyə olunur."
        result.append({
            "sensor_id": s["id"],
            "street": s["name"],
            "time": when,
            "level": s["risk"],
            "message": (
                f"Təzyiq normaldan {s['pressure_drop_pct']}% aşağıdır, "
                f"sızma ehtimalı {s['confidence']}%. {action}"
            ),
        })
    # Ən təcili olan yuxarıda görünsün
    result.sort(key=lambda a: 0 if a["level"] == "high" else 1)
    return result


@app.get("/api/sensors/{sensor_id}/history")
def history(sensor_id: str):
    """Qrafik üçün: bir küçənin 24 saatlıq təzyiq və axın datası."""
    for s in SENSORS:
        if s["id"] == sensor_id:
            return s["readings"]
    raise HTTPException(status_code=404, detail="Belə sensor yoxdur")


MAX_PHOTO_BYTES = 4 * 1024 * 1024   # Vercel sorğu limiti 4.5 MB-dır


@app.get("/api/config")
def config():
    """Admin paneli üçün ictimai Supabase ayarları (publishable açar gizli deyil)."""
    return {"supabase_url": supa._url(), "supabase_key": supa.public_key()}


@app.post("/api/report")
async def report(
    photo: UploadFile = File(...),
    note: Optional[str] = Form(None),
    lat: Optional[float] = Form(None),
    lng: Optional[float] = Form(None),
):
    """Vətəndaş foto-bildirişi: şəkli təhlil edir, Supabase-ə yazır, nəticəni qaytarır."""
    content_type = photo.content_type or ""
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Yalnız şəkil faylı qəbul olunur")
    data = await photo.read()
    if not data:
        raise HTTPException(status_code=400, detail="Şəkil boşdur")
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="Şəkil çox böyükdür (maks. 4 MB)")
    if lat is not None and not (-90 <= lat <= 90 and -180 <= (lng or 0) <= 180):
        lat = lng = None

    note = (note or "").strip()[:500] or None
    result = analyze_photo(data, content_type)
    report_id = supa.save_report(data, content_type, result, note=note, lat=lat, lng=lng)
    return {**result, "id": report_id, "saved": report_id is not None}
