from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

import sensors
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
    return {"status": "ok", "app": "AquaGuard AI", "engine": sensors.engine(), "supabase": supa.enabled()}


@app.get("/api/sensors")
def sensors_now():
    """Xəritə üçün: hər sensorun cari vəziyyəti (sintetik data + əvvəlcədən AI təhlili)."""
    return sensors.all_sensors()


@app.get("/api/alerts")
def alerts_now():
    """Bildirişlər paneli üçün: hazırda problemi olan sensorlar (ən təcilisi yuxarıda)."""
    return sensors.alerts()


@app.get("/api/sensors/{sensor_id}/history")
def sensor_history(sensor_id: str):
    """Qrafik üçün: sensorun bu günkü ölçmələri (00:00-dan indiyədək)."""
    data = sensors.history(sensor_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Belə sensor yoxdur")
    return data


@app.get("/api/announcements")
def announcements():
    """İstifadəçi tərəfi üçün: adminin göndərdiyi, hazırda qüvvədə olan elanlar."""
    return supa.list_announcements()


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
