"""
Evolutia fata de evaluarea anterioara: progres, regres sau stabil, pentru fiecare valoare.
"""

# cheie, eticheta, unitate, ce e mai bine ("sus" / "jos" / "interval" / None), toleranta "stabil", zecimale
METRICS = [
    ("puls_repaus", "Puls în repaus", " BPM", "jos", 2, 0),
    ("hrv", "HRV înainte de efort", " ms", "sus", 4, 0),
    ("scadere_puls", "Recuperarea pulsului în 60 s", " BPM", "sus", 3, 0),
    ("flotari", "Flotări complete", "", "sus", 0, 0),
    ("cot_min_mediu", "Adâncimea flotării (cot)", "°", "jos", 3, 0),
    ("corp_drept_min", "Corp drept la flotări", "°", "sus", 2, 0),
    ("tempo_scor", "Scor tempo", "/100", "sus", 4, 0),
    ("tempo_cv", "Variația ritmului", "%", "jos", 3, 0),
    ("oboseala_emg", "Oboseala musculară (EMG)", "", "jos", 0.05, 2),
    ("body_fat", "Body fat estimat", "%", "interval", 0.8, 1),
    ("talie_cm", "Talie (scanare)", " cm", None, 1.0, 0),
    ("greutate", "Greutate", " kg", None, 0.5, 1),
    ("potrivire", "Potrivire cu sportul", "/100", "sus", 2, 0),
]


def session_record(results, profile):
    """Valorile unei sesiuni care se salveaza pe card si se compara data viitoare."""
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
    """Intoarce randurile tabelului de evolutie si un rezumat."""
    if not prev:
        return {"rows": [], "progres": 0, "regres": 0, "stabil": 0, "data": None}
    rows, counts = [], {"progres": 0, "regres": 0, "stabil": 0}
    for key, label, unit, better, tol, dec in METRICS:
        a, b = prev.get(key), cur.get(key)
        if a is None or b is None:
            continue
        if key == "potrivire" and prev.get("sport") != cur.get("sport"):
            continue                               # alt sport: nu se compara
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
