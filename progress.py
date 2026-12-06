"""
Progress compared with the previous assessment: improved, declined or stable, for each value.
"""

# key, label, unit, which way is better ("sus" = higher / "jos" = lower / "interval" / None),
# tolerance for "stable", decimals
METRICS = [
    ("puls_repaus", "Resting heart rate", " BPM", "jos", 2, 0),
    ("hrv", "HRV before exercise", " ms", "sus", 4, 0),
    ("scadere_puls", "Heart rate recovery in 30 s", " BPM", "sus", 3, 0),
    ("flotari", "Full push-ups", "", "sus", 0, 0),
    ("cot_min_mediu", "Push-up depth (elbow)", "°", "jos", 3, 0),
    ("corp_drept_min", "Straight body in push-ups", "°", "sus", 2, 0),
    ("tempo_scor", "Tempo score", "/100", "sus", 4, 0),
    ("tempo_cv", "Rhythm variation", "%", "jos", 3, 0),
    ("oboseala_emg", "Muscle fatigue (EMG)", "", "jos", 0.05, 2),
    ("body_fat", "Estimated body fat", "%", "interval", 0.8, 1),
    ("talie_cm", "Waist (scan)", " cm", None, 1.0, 0),
    ("greutate", "Weight", " kg", None, 0.5, 1),
    ("potrivire", "Fit with the sport", "/100", "sus", 2, 0),
]


def session_record(results, profile):
    """The values of a session that are saved on the card and compared next time."""
    from datetime import datetime
    pf = results.get("flotari") or {}
    t = pf.get("tempo") or {}
    emg = results.get("emg") or {}
    return {
        "data": datetime.now().isoformat(timespec="minutes"),
        "sport": results.get("sport"),
        "puls_repaus": results.get("puls_repaus"),
        "hrv": results.get("hrv"),
        "scadere_puls": results.get("scadere_puls"),
        "flotari": pf.get("repetari"),
        "cot_min_mediu": pf.get("cot_min_mediu"),
        "corp_drept_min": pf.get("corp_drept_min"),
        "tempo_scor": results.get("tempo_scor"),
        "tempo_cv": t.get("cv") * 100 if t.get("cv") is not None else None,
        "oboseala_emg": emg.get("fatigue_index") if emg.get("ok") else None,
        "body_fat": (results.get("body_fat") or {}).get("procent"),
        "talie_cm": (results.get("scanare") or {}).get("talie_circ_cm"),
        "greutate": profile.get("greutate"),
        "potrivire": results.get("potrivire"),
    }


def compare(prev, cur, bf_range):
    """Returns the rows of the progress table and a summary.
    Verdict codes (stored in the data): progres = improved, regres = declined,
    stabil = stable, schimbare = changed."""
    if not prev:
        return {"rows": [], "progres": 0, "regres": 0, "stabil": 0, "data": None}
    rows, counts = [], {"progres": 0, "regres": 0, "stabil": 0}
    for key, label, unit, better, tol, dec in METRICS:
        a, b = prev.get(key), cur.get(key)
        if a is None or b is None:
            continue
        if key == "potrivire" and prev.get("sport") != cur.get("sport"):
            continue                               # different sport: not compared
        d = b - a
        if abs(d) <= tol:
            verdict = "stabil"
        elif better == "sus":
            verdict = "progres" if d > 0 else "regres"
        elif better == "jos":
            verdict = "progres" if d < 0 else "regres"
        elif better == "interval":
            lo, hi = bf_range
            dist = lambda v: max(lo - v, v - hi, 0)
            verdict = ("progres" if dist(b) < dist(a) else "regres" if dist(b) > dist(a) else "stabil")
        else:
            verdict = "schimbare"
        if verdict in counts:
            counts[verdict] += 1
        rows.append({"eticheta": label, "anterior": a, "acum": b, "diferenta": d,
                     "unitate": unit, "zecimale": dec, "verdict": verdict})
    return {"rows": rows, "data": prev.get("data"), **counts}
