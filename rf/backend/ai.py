import math

import numpy as np
from sklearn.ensemble import IsolationForest

from data import SENSORS, HISTORY

WINDOW = 6    # son 6 ölçməyə (1 saat) baxırıq
MIN_BAD = 4   # bunlardan ən az 4-ü qeyri-adi olsa, həyəcan veririk


def features(readings):
    """Hər ölçməni rəqəmlər cərgəsinə çeviririk: təzyiq, axın, günün saatı."""
    rows = []
    for r in readings:
        angle = 2 * math.pi * r["hour"] / 24
        rows.append([r["pressure"], r["flow"], math.sin(angle), math.cos(angle)])
    return np.array(rows)


# 1) Hər sensor üçün model öyrədilir: yalnız NORMAL günlərə baxıb "normal nədir" öyrənir
MODELS = {}
EXPECTED_PRESSURE = {}

for s in SENSORS:
    past = HISTORY[s["id"]]
    model = IsolationForest(n_estimators=100, contamination=0.01, random_state=42)
    model.fit(features(past))
    MODELS[s["id"]] = model

    by_hour = {}
    for r in past:
        by_hour.setdefault(int(r["hour"]), []).append(r["pressure"])
    EXPECTED_PRESSURE[s["id"]] = {h: float(np.median(v)) for h, v in by_hour.items()}


def analyze_sensor(s):
    readings = s["readings"]
    model = MODELS[s["id"]]
    X = features(readings)
    flags = model.predict(X) == -1        # True = qeyri-adi ölçmə
    scores = model.decision_function(X)   # nə qədər mənfidirsə, o qədər qeyri-adi

    # Həyəcan nə vaxt verilib? Pəncərədə ən az MIN_BAD qeyri-adi ölçmə olan ilk an
    alert_time = None
    for i in range(WINDOW - 1, len(readings)):
        if flags[i - WINDOW + 1: i + 1].sum() >= MIN_BAD:
            alert_time = readings[i]["time"]
            break

    # Problem hazırda davam edirmi?
    active = bool(flags[-WINDOW:].sum() >= MIN_BAD)

    last = readings[-1]
    expected = EXPECTED_PRESSURE[s["id"]].get(int(last["hour"]), last["pressure"])
    drop = max(0.0, (expected - last["pressure"]) / expected)

    risk, issue, confidence = "low", "none", 0
    if active:
        issue = "leak"
        risk = "high" if drop >= 0.25 else "medium"
        ai_part = 300 * -float(np.mean(scores[-WINDOW:]))   # AI-ın qeyri-adilik siqnalı
        drop_part = 0.8 * drop * 100                        # təzyiq düşməsinin gücü
        confidence = int(min(99, max(50, 50 + ai_part + drop_part)))

    return {
        "id": s["id"],
        "name": s["name"],
        "lat": s["lat"],
        "lng": s["lng"],
        "pressure": last["pressure"],
        "flow": last["flow"],
        "risk": risk,
        "issue": issue,
        "confidence": confidence,
        "pressure_drop_pct": round(drop * 100),
        "alert_time": alert_time if active else None,
    }


def analyze_all():
    return [analyze_sensor(s) for s in SENSORS]