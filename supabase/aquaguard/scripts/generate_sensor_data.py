"""AquaGuard AI — sintetik sensor datasının generatoru.

Bu skript serverdə YOX, sizin kompüterinizdə bir dəfə işə salınır:

    pip install -r scripts/requirements.txt
    python scripts/generate_sensor_data.py

Nə edir:
  1. 15 sensor üçün 14 "normal" gün + 1 "bu gün" datası yaradır (hər 10 dəqiqədən bir:
     təzyiq, axın sürəti, drenaj doluluğu).
  2. "Bu gün"ə ssenarilər qoyur: sızma, boru partlayışı, aşağı təzyiq, daşqın.
  3. Hər sensor üçün IsolationForest modelini normal günlərdə öyrədir və bu günün
     hər 10 dəqiqəsi üçün vəziyyəti (risk, problem növü, ehtimal) hesablayır.
  4. Nəticəni public/data/sensors.json faylına yazır.

Sayt bu faylı statik oxuyur və cari Bakı vaxtına uyğun anı göstərir. Beləliklə
sensor hissəsi serverdən asılı deyil və ağır AI kitabxanaları Vercel-ə yüklənmir.
"""
import json
import math
import os
import random
from datetime import datetime, timezone

import numpy as np
from sklearn.ensemble import IsolationForest

SEED = 42
STEP_MIN = 10
POINTS = 24 * 60 // STEP_MIN       # 144 ölçmə / gün
TRAIN_DAYS = 14
WINDOW, MIN_BAD = 6, 4             # son 1 saatın ən az 4 ölçməsi qeyri-adidirsə -> həyəcan

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "data", "sensors.json")

# id, ad, rayon, lat, lng, ssenari
SENSORS = [
    ("S1",  "Nizami küçəsi",               "Səbail",     40.3765, 49.8395, None),
    ("S2",  "Neftçilər prospekti",         "Səbail",     40.3685, 49.8430, {"type": "leak", "start": 14.0, "strength": 0.5}),
    ("S3",  "28 May küçəsi",               "Nəsimi",     40.3800, 49.8520, None),
    ("S4",  "Azadlıq prospekti",           "Nəsimi",     40.4180, 49.8700, {"type": "leak", "start": 2.0, "strength": 1.0}),
    ("S5",  "Bakıxanov küçəsi",            "Nəsimi",     40.3950, 49.8200, {"type": "flood", "start": 15.0, "peak": 93, "rise": 2.5}),
    ("S6",  "Füzuli küçəsi",               "Nəsimi",     40.3830, 49.8620, None),
    ("S7",  "Həsən bəy Zərdabi prospekti", "Yasamal",    40.3910, 49.8040, {"type": "flood", "start": 6.0, "peak": 79, "rise": 1.5, "fall": 4.0}),
    ("S8",  "Hüseyn Cavid prospekti",      "Yasamal",    40.3785, 49.8135, {"type": "burst", "start": 9.5, "end": 13.0}),
    ("S9",  "Tbilisi prospekti",           "Yasamal",    40.4030, 49.8100, None),
    ("S10", "Babək prospekti",             "Xətai",      40.4040, 49.8950, {"type": "leak", "start": 17.0, "strength": 0.45}),
    ("S11", "Heydər Əliyev prospekti",     "Nərimanov",  40.4120, 49.9300, None),
    ("S12", "Atatürk prospekti",           "Nərimanov",  40.4060, 49.8560, None),
    ("S13", "Xətai prospekti",             "Xətai",      40.3860, 49.8720, {"type": "lowpressure", "start": 0.5, "end": 5.0}),
    ("S14", "Qara Qarayev prospekti",      "Nizami",     40.4180, 49.9480, None),
    ("S15", "Zığ şosesi",                  "Suraxanı",   40.3700, 49.9100, {"type": "flood", "start": 19.5, "peak": 82, "rise": 3.5}),
]


def demand(hour):
    """Gün ərzində su istifadəsi: səhər və axşam pik, gecə az."""
    morning = math.exp(-((hour - 7.5) ** 2) / 3)
    evening = math.exp(-((hour - 19.5) ** 2) / 4)
    return 0.35 + 0.65 * max(morning, evening)


def make_day(rng, base, scenario=None):
    rows = []
    for i in range(POINTS):
        h = i * STEP_MIN / 60
        d = demand(h)
        p = base["p"] - 0.5 * d + rng.gauss(0, 0.05)
        f = base["f"] * d + rng.gauss(0, 1.2)
        dr = base["dr"] + 4 * math.sin(i / 23) + rng.gauss(0, 1.5)

        if scenario:
            t = scenario["type"]
            s = scenario["start"]
            if t == "leak" and h >= s:
                ramp = min(1.0, h - s)
                p -= 1.6 * scenario["strength"] * ramp
                f += 22 * scenario["strength"] * ramp
            elif t == "burst" and s <= h < scenario["end"]:
                ramp = min(1.0, (h - s) * 4)        # 15 dəqiqəyə tam güc
                p -= 2.4 * ramp
                f += 45 * ramp
            elif t == "lowpressure" and s <= h < scenario["end"]:
                ramp = min(1.0, (h - s) * 2, (scenario["end"] - h) * 2)
                p -= 1.1 * ramp
                f -= 2 * ramp
            elif t == "flood" and h >= s:
                rise = scenario["rise"]
                fall = scenario.get("fall", 6.0)
                if h < s + rise:
                    level = base["dr"] + (scenario["peak"] - base["dr"]) * (h - s) / rise
                else:
                    level = scenario["peak"] - (scenario["peak"] - base["dr"]) * min(1.0, (h - s - rise) / fall)
                dr = max(dr, level + rng.gauss(0, 1.2))

        rows.append((round(h, 3), round(p, 2), round(max(f, 0), 1), round(min(max(dr, 0), 100))))
    return rows


def features(rows):
    out = []
    for h, p, f, _ in rows:
        a = 2 * math.pi * h / 24
        out.append([p, f, math.sin(a), math.cos(a)])
    return np.array(out)


def analyze(train_days, today):
    model = IsolationForest(n_estimators=150, contamination=0.01, random_state=SEED)
    model.fit(features([r for day in train_days for r in day]))

    exp_p, exp_f = {}, {}
    for day in train_days:
        for i, (_, p, f, _) in enumerate(day):
            exp_p.setdefault(i // 6, []).append(p)
            exp_f.setdefault(i // 6, []).append(f)
    exp_p = {k: float(np.median(v)) for k, v in exp_p.items()}
    exp_f = {k: float(np.median(v)) for k, v in exp_f.items()}

    X = features(today)
    flags = model.predict(X) == -1
    scores = model.decision_function(X)

    risk, issue, conf, drop = [], [], [], []
    episode = None   # hazırkı boru probleminin növü: epizod boyu sabit qalır
    for i, (_, p, f, dr) in enumerate(today):
        lo = max(0, i - WINDOW + 1)
        active = flags[lo: i + 1].sum() >= MIN_BAD
        ep, ef = exp_p[i // 6], exp_f[i // 6]
        d = max(0.0, (ep - p) / ep)

        r, k, c = "l", "n", 0
        if active:
            if episode is None:
                # Növü epizodun başlanğıcında təyin edirik:
                #  - 30 dəqiqədə ≥1.4 bar düşmə -> boru partlayışı (qəfil)
                #  - axın normaldan çoxdursa -> sızma
                #  - axın normaldırsa, yalnız təzyiq düşübsə -> aşağı təzyiq (nasos/klapan)
                fall = max(today[j - 3][1] - today[j][1] for j in range(max(3, i - 6), i + 1))
                rises = [(today[j][2] - exp_f[j // 6]) / exp_f[j // 6] for j in range(lo, i + 1)]
                if fall >= 1.4:
                    episode = "b"
                elif sum(rises) / len(rises) > 0.08:
                    episode = "l"
                else:
                    episode = "p"
            k = episode
            ai_part = 300 * -float(np.mean(scores[lo: i + 1]))
            c = int(min(99, max(50, 50 + ai_part + 0.8 * d * 100)))
            if k == "b":
                r = "h"
            elif k == "l":
                r = "h" if d >= 0.25 else "m"
            else:
                r = "m"
        else:
            episode = None

        # Drenaj həddi (daşqın riski) — boru problemi yoxdursa və ya daha ciddidirsə
        if dr >= 70:
            fr = "h" if dr >= 85 else "m"
            if k == "n" or (fr == "h" and r != "h"):
                r, k, c = fr, "f", int(min(99, 50 + (dr - 60) * 1.4))

        risk.append(r)
        issue.append(k)
        conf.append(c)
        drop.append(round(d * 100))

    # Hər anda: hazırkı problemin başladığı addım
    start = []
    for i, k in enumerate(issue):
        if k == "n":
            start.append(-1)
        elif i > 0 and issue[i - 1] == k:
            start.append(start[i - 1])
        else:
            start.append(i)
    return "".join(risk), "".join(issue), conf, drop, start


def main():
    rng = random.Random(SEED)
    out = []
    for sid, name, district, lat, lng, scenario in SENSORS:
        base = {"p": rng.uniform(4.2, 5.0), "f": rng.uniform(30, 70), "dr": rng.uniform(12, 28)}
        train = [make_day(rng, base) for _ in range(TRAIN_DAYS)]
        today = make_day(rng, base, scenario)
        risk, issue, conf, drop, start = analyze(train, today)
        out.append({
            "id": sid, "name": name, "district": district, "lat": lat, "lng": lng,
            "p": [r[1] for r in today],
            "f": [r[2] for r in today],
            "d": [r[3] for r in today],
            "risk": risk, "issue": issue, "conf": conf, "drop": drop, "start": start,
        })
        print(f"{sid:4} {name:30} risk: {''.join(sorted(set(risk)))}  issue: {''.join(sorted(set(issue)))}")

    doc = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "engine": "isolation_forest",
        "step_min": STEP_MIN,
        "timezone": "Asia/Baku",
        "note": "Sintetik data. Hər element bu günün 10 dəqiqəlik addımıdır (00:00-dan başlayaraq).",
        "codes": {
            "risk": {"l": "low", "m": "medium", "h": "high"},
            "issue": {"n": "none", "l": "leak", "b": "burst", "p": "lowpressure", "f": "flood"},
        },
        "sensors": out,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
    print("Yazıldı:", OUT, f"({os.path.getsize(OUT) // 1024} KB)")


if __name__ == "__main__":
    main()
