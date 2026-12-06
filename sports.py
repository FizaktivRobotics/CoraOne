"""
Sport profiles: what matters in each sport and which recommendations the athlete
receives. The thresholds are indicative, for a prototype; adjust them with a coach.

Each area gets a 0-100 score from the measurements. For the chosen sport, the areas
are ranked by (100 - score) x importance in that sport: the first ones are where
the athlete has the most to gain.
"""
import numpy as np

AREAS = {
    "compozitie": "Body composition",
    "cardio": "Cardio fitness",
    "recuperare": "Recovery (HRV)",
    "forta_sus": "Upper body strength",
    "forta_jos": "Leg strength and mobility",
    "stabilitate": "Stability and symmetry",
    "rezistenta": "Muscular endurance",
}

# importance of each area (1-5) + indicative body fat range (men, women)
SPORTS = {
    "Football": {"bf": ((8, 14), (14, 22)), "imp": dict(compozitie=3, cardio=5, recuperare=4, forta_sus=2, forta_jos=5, stabilitate=5, rezistenta=4)},
    "Basketball": {"bf": ((8, 14), (16, 24)), "imp": dict(compozitie=3, cardio=4, recuperare=4, forta_sus=3, forta_jos=5, stabilitate=5, rezistenta=3)},
    "Distance running / marathon": {"bf": ((5, 12), (12, 20)), "imp": dict(compozitie=4, cardio=5, recuperare=5, forta_sus=1, forta_jos=3, stabilitate=4, rezistenta=4)},
    "Sprint / athletics": {"bf": ((6, 12), (12, 20)), "imp": dict(compozitie=4, cardio=3, recuperare=3, forta_sus=2, forta_jos=5, stabilitate=4, rezistenta=2)},
    "Swimming": {"bf": ((9, 15), (14, 24)), "imp": dict(compozitie=2, cardio=5, recuperare=4, forta_sus=5, forta_jos=3, stabilitate=4, rezistenta=4)},
    "Boxing / martial arts": {"bf": ((7, 14), (14, 22)), "imp": dict(compozitie=4, cardio=5, recuperare=4, forta_sus=5, forta_jos=3, stabilitate=4, rezistenta=5)},
    "Cycling": {"bf": ((6, 13), (12, 20)), "imp": dict(compozitie=4, cardio=5, recuperare=5, forta_sus=1, forta_jos=4, stabilitate=3, rezistenta=5)},
    "Tennis": {"bf": ((8, 15), (15, 24)), "imp": dict(compozitie=3, cardio=4, recuperare=4, forta_sus=3, forta_jos=4, stabilitate=5, rezistenta=3)},
    "Volleyball": {"bf": ((9, 15), (15, 24)), "imp": dict(compozitie=3, cardio=3, recuperare=3, forta_sus=4, forta_jos=5, stabilitate=4, rezistenta=3)},
    "Gym / strength": {"bf": ((8, 16), (16, 24)), "imp": dict(compozitie=3, cardio=2, recuperare=4, forta_sus=5, forta_jos=5, stabilitate=5, rezistenta=3)},
}

TIPS = {
    "compozitie": "Adjust your diet together with a coach or nutritionist; track your waist, not just your weight.",
    "cardio": "Add 2–3 aerobic sessions per week, at a pace where you can still talk (zone 2), 30–45 minutes each.",
    "recuperare": "Prioritise sleep (7–9 hours) and schedule easy days after hard ones; a low HRV signals fatigue.",
    "forta_sus": "Do push-ups with a straight body, full descent and a firm push up; add back exercises (pull-ups, rows).",
    "forta_jos": "Deeper, controlled squats; add lunges and ankle and hip mobility exercises.",
    "stabilitate": "Glute and core exercises (plank, bridge, side lunges); keep your knees in line with your toes.",
    "rezistenta": "Longer sets at moderate intensity with short rests, so your muscles tire more slowly.",
}

SPECIFIC = {
    "Football": {"stabilitate": "Knees caving inwards raise the risk of ligament injuries, which are common in football: work on your glutes and single-leg landings."},
    "Basketball": {"forta_jos": "For higher jumps: full squats and plyometric jumps, with controlled landings."},
    "Distance running / marathon": {"cardio": "Increase volume gradually (at most 10% per week), with most kilometres at an easy pace."},
    "Swimming": {"forta_sus": "Shoulders and back drive swimming: pull-ups, rows and resistance-band exercises for the rotator cuff."},
    "Boxing / martial arts": {"rezistenta": "2–3 minute rounds on the bag or with a jump rope, with short rests, mimic the effort of a bout."},
    "Cycling": {"stabilitate": "A stable core transfers power to the pedals: planks and anti-rotation exercises."},
    "Tennis": {"stabilitate": "Tennis is asymmetric: compensate with exercises for your non-dominant side."},
    "Gym / strength": {"forta_jos": "Squat depth matters: work on mobility before you add weight."},
}


def lin(v, bad, good):
    if v is None:
        return None
    return float(np.clip((v - bad) / (good - bad) * 100, 0, 100))


def avg(vals):
    vals = [v for v in vals if v is not None]
    return float(np.mean(vals)) if vals else None


def area_scores(r, sport, sex):
    """r = all measured results. Returns the 0-100 score for each area."""
    s = {}
    bf = (r.get("body_fat") or {}).get("procent")
    if bf is not None:
        lo, hi = SPORTS[sport]["bf"][0 if sex == "M" else 1]
        dist = max(lo - bf, bf - hi, 0)          # how far it is from the sport's range
        s["compozitie"] = lin(dist, 10, 0)
    else:
        s["compozitie"] = None
    s["cardio"] = avg([lin(r.get("puls_repaus"), 90, 50), lin(r.get("scadere_puls"), 4, 18)])
    s["recuperare"] = lin(r.get("hrv"), 15, 70)
    p = r.get("flotari") or {}
    t = p.get("tempo") or {}
    s["forta_sus"] = avg([lin(p.get("repetari"), 0, 5), lin(p.get("cot_min_mediu"), 120, 85),
                          lin(t.get("urcare"), 2.5, 1.0)]) if p else None
    # no squats in the test: the legs area is not measured (shown as "—")
    s["forta_jos"] = None
    sc = r.get("scanare") or {}
    s["stabilitate"] = avg([
        lin(p.get("corp_drept_min"), 145, 170) if p else None,
        lin(abs(sc["inclinare_umeri_grade"]), 6, 1) if "inclinare_umeri_grade" in sc else None,
        lin(abs(sc["inclinare_bazin_grade"]), 6, 1) if "inclinare_bazin_grade" in sc else None,
    ])
    emg = r.get("emg") or {}
    s["rezistenta"] = avg([
        lin(emg.get("fatigue_index"), 1.5, 1.05) if emg.get("ok") else None,
        lin(t.get("incetinire"), 1.6, 1.05) if t else None,
    ])
    return s


def recommendations(r, sport, sex):
    scores = area_scores(r, sport, sex)
    imp = SPORTS[sport]["imp"]
    known = {k: v for k, v in scores.items() if v is not None}
    gaps = sorted(known, key=lambda k: (100 - known[k]) * imp[k], reverse=True)
    strengths = sorted(known, key=lambda k: known[k] * imp[k], reverse=True)
    improve = []
    for k in gaps[:3]:
        if known[k] >= 85:
            continue
        tip = SPECIFIC.get(sport, {}).get(k, TIPS[k])
        improve.append({"zona": AREAS[k], "scor": known[k], "importanta": imp[k], "sfat": tip})
    total_w = sum(imp[k] for k in known) or 1
    fit = sum(known[k] * imp[k] for k in known) / total_w if known else None
    return {
        "scoruri": {AREAS[k]: v for k, v in scores.items()},
        "potrivire": fit,
        "puncte_forte": [AREAS[k] for k in strengths[:2] if known[k] >= 60],
        "de_imbunatatit": improve,
        "body_fat_tinta": SPORTS[sport]["bf"][0 if sex == "M" else 1],
    }
