"""Sensor API üçün: public/data/sensors.json faylını oxuyur (ağır kitabxana yoxdur).

Data və AI təhlili scripts/generate_sensor_data.py ilə əvvəlcədən hazırlanıb.
Burada yalnız cari Bakı vaxtına uyğun an seçilir — frontend-dəki sensors.js ilə eyni məntiq.
"""
import json
import os
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FILE = os.path.join(ROOT, "public", "data", "sensors.json")
BAKU_TZ = timezone(timedelta(hours=4))   # Azərbaycanda yay saatı yoxdur

RISK = {"l": "low", "m": "medium", "h": "high"}
ISSUE = {"n": "none", "l": "leak", "b": "burst", "p": "lowpressure", "f": "flood"}

_doc = None


def _load():
    global _doc
    if _doc is None:
        with open(DATA_FILE, encoding="utf-8") as fh:
            _doc = json.load(fh)
    return _doc


def engine():
    try:
        return _load().get("engine", "unknown")
    except OSError:
        return "missing"


def _index(now=None):
    doc = _load()
    now = now or datetime.now(BAKU_TZ)
    step = doc.get("step_min", 10)
    n = len(doc["sensors"][0]["p"])
    return min(n - 1, (now.hour * 60 + now.minute) // step), step


def _hhmm(i, step):
    m = i * step
    return f"{m // 60:02d}:{m % 60:02d}"


def _sensor_at(s, i, step):
    return {
        "id": s["id"],
        "name": s["name"],
        "district": s["district"],
        "lat": s["lat"],
        "lng": s["lng"],
        "pressure": s["p"][i],
        "flow": s["f"][i],
        "drain": s["d"][i],
        "risk": RISK.get(s["risk"][i], "low"),
        "issue": ISSUE.get(s["issue"][i], "none"),
        "confidence": s["conf"][i],
        "pressure_drop_pct": s["drop"][i],
        "alert_time": _hhmm(s["start"][i], step) if s["start"][i] >= 0 else None,
    }


def all_sensors(now=None):
    i, step = _index(now)
    return [_sensor_at(s, i, step) for s in _load()["sensors"]]


def _message(x):
    crew = "Ekipaj göndərilməlidir." if x["risk"] == "high" else "Əlavə yoxlama tövsiyə olunur."
    dp, c = x["pressure_drop_pct"], x["confidence"]
    if x["issue"] == "burst":
        return f"Təzyiq qəfil {dp}% düşüb, axın kəskin artıb. Boru partlayışı ehtimalı {c}%. Ekipaj dərhal göndərilməlidir."
    if x["issue"] == "leak":
        return f"Təzyiq normaldan {dp}% aşağıdır, axın artıb. Sızma ehtimalı {c}%. {crew}"
    if x["issue"] == "lowpressure":
        return f"Təzyiq normaldan {dp}% aşağıdır, axın isə normaldır. Nasos və ya klapan problemi ola bilər. {crew}"
    if x["issue"] == "flood":
        tail = "Təcili tədbir görülməlidir." if x["risk"] == "high" else "Vəziyyət izlənilir."
        return f"Drenaj {x['drain']}% doludur, daşqın riski {c}%. {tail}"
    return ""


def alerts(now=None):
    order = {"high": 0, "medium": 1, "low": 2}
    items = [x for x in all_sensors(now) if x["issue"] != "none"]
    items.sort(key=lambda x: (order[x["risk"]], x["alert_time"] or ""))
    return [{
        "sensor_id": x["id"],
        "street": x["name"],
        "district": x["district"],
        "time": x["alert_time"],
        "level": x["risk"],
        "issue": x["issue"],
        "message": _message(x),
    } for x in items]


def history(sensor_id, now=None):
    i, step = _index(now)
    for s in _load()["sensors"]:
        if s["id"] == sensor_id:
            return [
                {"hour": k * step / 60, "pressure": s["p"][k], "flow": s["f"][k], "drain": s["d"][k]}
                for k in range(i + 1)
            ]
    return None
