import math
import random
from datetime import datetime, timedelta, timezone

random.seed(42)  # hər dəfə eyni nəticə çıxsın

SENSORS_INFO = [
    {"id": "S1", "name": "Nizami küçəsi", "lat": 40.4052, "lng": 49.8360},
    {"id": "S2", "name": "Neftçilər prospekti", "lat": 40.3685, "lng": 49.8430},
    {"id": "S3", "name": "28 May küçəsi", "lat": 40.3800, "lng": 49.8520},
    {"id": "S4", "name": "Azadlıq prospekti", "lat": 40.4180, "lng": 49.8700},
    {"id": "S5", "name": "Bakıxanov küçəsi", "lat": 40.3950, "lng": 49.8200},
]

# Qəsdən sızma (yalnız bu günün datasında)
LEAKS = {
    "S4": {"start_hour": 2.0, "strength": 1.0},
    "S2": {"start_hour": 14.0, "strength": 0.5},
}

STEP_MIN = 10
POINTS = 24 * 60 // STEP_MIN   # bir gündə 144 ölçmə
HISTORY_DAYS = 7               # AI-ın öyrənəcəyi "normal" günlər

# Hər sensorun öz normal səviyyəsi var
BASES = {
    s["id"]: {
        "pressure": random.uniform(4.2, 5.0),
        "flow": random.uniform(40, 60),
    }
    for s in SENSORS_INFO
}


def demand(hour):
    """Gün ərzində su istifadəsi: səhər və axşam pik, gecə az."""
    morning = math.exp(-((hour - 7.5) ** 2) / 3)
    evening = math.exp(-((hour - 19.5) ** 2) / 4)
    return 0.35 + 0.65 * max(morning, evening)


def make_day(sensor_id, day_start, leak=None):
    base = BASES[sensor_id]
    out = []
    for i in range(POINTS):
        t = day_start + timedelta(minutes=i * STEP_MIN)
        hour = t.hour + t.minute / 60
        d = demand(hour)
        pressure = base["pressure"] - 0.5 * d + random.gauss(0, 0.05)
        flow = base["flow"] * d + random.gauss(0, 1.2)
        if leak and hour >= leak["start_hour"]:
            ramp = min(1.0, hour - leak["start_hour"])
            pressure -= 1.6 * leak["strength"] * ramp
            flow += 22 * leak["strength"] * ramp
        out.append({
            "time": t.isoformat(),
            "hour": round(hour, 2),
            "pressure": round(pressure, 2),
            "flow": round(max(flow, 0), 1),
        })
    return out


# Vercel serverləri UTC ilə işləyir, ona görə Bakı vaxtını (UTC+4) açıq göstəririk
BAKU_TZ = timezone(timedelta(hours=4))
TODAY = datetime.now(BAKU_TZ).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)

SENSORS = []   # bu günün datası (sızmalarla)
HISTORY = {}   # keçmiş normal günlər (AI bunu öyrənir)

for info in SENSORS_INFO:
    leak = LEAKS.get(info["id"])
    SENSORS.append({**info, "readings": make_day(info["id"], TODAY, leak)})
    past = []
    for k in range(1, HISTORY_DAYS + 1):
        past.extend(make_day(info["id"], TODAY - timedelta(days=k)))
    HISTORY[info["id"]] = past


    # ---- DEMO: jüri qarşısında sızmanı canlı göstərmək üçün ----
# S1 (Nizami küçəsi) üçün ayrı bir gün: saat 12:00-da sızma başlayır
DEMO_SENSOR_ID = "S1"
DEMO_READINGS = make_day("S1", TODAY, {"start_hour": 12.0, "strength": 1.0})