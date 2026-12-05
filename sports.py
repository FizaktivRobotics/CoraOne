"""
Profilurile sporturilor: ce conteaza in fiecare sport si ce recomandari primeste
sportivul. Pragurile sunt orientative, pentru un prototip; ajustati-le cu un antrenor.

Fiecare zona primeste un scor 0-100 din masuratori. Pentru sportul ales, zonele
se ordoneaza dupa (100 - scor) x importanta in acel sport: primele sunt cele
unde sportivul are cel mai mult de castigat.
"""
import numpy as np

AREAS = {
    "compozitie": "Compoziție corporală",
    "cardio": "Condiție cardio",
    "recuperare": "Recuperare (HRV)",
    "forta_sus": "Forța trunchiului superior",
    "forta_jos": "Forța și mobilitatea picioarelor",
    "stabilitate": "Stabilitate și simetrie",
    "rezistenta": "Rezistență musculară",
}

# importanta fiecarei zone (1-5) + intervalul orientativ de body fat (barbati, femei)
SPORTS = {
    "Fotbal": {"bf": ((8, 14), (14, 22)), "imp": dict(compozitie=3, cardio=5, recuperare=4, forta_sus=2, forta_jos=5, stabilitate=5, rezistenta=4)},
    "Baschet": {"bf": ((8, 14), (16, 24)), "imp": dict(compozitie=3, cardio=4, recuperare=4, forta_sus=3, forta_jos=5, stabilitate=5, rezistenta=3)},
    "Alergare de fond / maraton": {"bf": ((5, 12), (12, 20)), "imp": dict(compozitie=4, cardio=5, recuperare=5, forta_sus=1, forta_jos=3, stabilitate=4, rezistenta=4)},
    "Sprint / atletism": {"bf": ((6, 12), (12, 20)), "imp": dict(compozitie=4, cardio=3, recuperare=3, forta_sus=2, forta_jos=5, stabilitate=4, rezistenta=2)},
    "Înot": {"bf": ((9, 15), (14, 24)), "imp": dict(compozitie=2, cardio=5, recuperare=4, forta_sus=5, forta_jos=3, stabilitate=4, rezistenta=4)},
    "Box / arte marțiale": {"bf": ((7, 14), (14, 22)), "imp": dict(compozitie=4, cardio=5, recuperare=4, forta_sus=5, forta_jos=3, stabilitate=4, rezistenta=5)},
    "Ciclism": {"bf": ((6, 13), (12, 20)), "imp": dict(compozitie=4, cardio=5, recuperare=5, forta_sus=1, forta_jos=4, stabilitate=3, rezistenta=5)},
    "Tenis": {"bf": ((8, 15), (15, 24)), "imp": dict(compozitie=3, cardio=4, recuperare=4, forta_sus=3, forta_jos=4, stabilitate=5, rezistenta=3)},
    "Volei": {"bf": ((9, 15), (15, 24)), "imp": dict(compozitie=3, cardio=3, recuperare=3, forta_sus=4, forta_jos=5, stabilitate=4, rezistenta=3)},
    "Sală / forță": {"bf": ((8, 16), (16, 24)), "imp": dict(compozitie=3, cardio=2, recuperare=4, forta_sus=5, forta_jos=5, stabilitate=5, rezistenta=3)},
}

TIPS = {
    "compozitie": "Ajustează alimentația împreună cu un antrenor sau nutriționist; urmărește talia, nu doar greutatea.",
    "cardio": "Adaugă 2–3 antrenamente aerobe pe săptămână, în ritm în care poți vorbi (zona 2), 30–45 de minute.",
    "recuperare": "Prioritizează somnul (7–9 ore) și pune zile ușoare după cele grele; HRV-ul scăzut arată oboseală.",
    "forta_sus": "Lucrează flotările cu corpul drept, coborâre completă și urcare fermă; adaugă exerciții de spate (tracțiuni, ramat).",
    "forta_jos": "Genuflexiuni mai adânci, controlate; adaugă fandări și exerciții pentru mobilitatea gleznei și șoldului.",
    "stabilitate": "Exerciții pentru fesieri și trunchi (plank, pod, fandări laterale); genunchii pe linia vârfurilor.",
    "rezistenta": "Seturi mai lungi la intensitate moderată și pauze scurte, ca mușchii să obosească mai greu.",
}

SPECIFIC = {
    "Fotbal": {"stabilitate": "Genunchii care intră spre interior cresc riscul de accidentări de ligamente, frecvente în fotbal: lucrează fesierii și aterizările pe un picior."},
    "Baschet": {"forta_jos": "Pentru sărituri mai înalte: genuflexiuni complete și sărituri pliometrice, cu aterizare controlată."},
    "Alergare de fond / maraton": {"cardio": "Crește volumul treptat (cel mult cu 10% pe săptămână), cu majoritatea kilometrilor în ritm ușor."},
    "Înot": {"forta_sus": "Umerii și spatele duc înotul: tracțiuni, ramat și exerciții cu banda elastică pentru rotatori."},
    "Box / arte marțiale": {"rezistenta": "Runde de 2–3 minute la sac sau coardă, cu pauze scurte, imită efortul din meci."},
    "Ciclism": {"stabilitate": "Trunchiul stabil transmite forța în pedale: plank și exerciții anti-rotație."},
    "Tenis": {"stabilitate": "Tenisul e asimetric: compensează cu exerciții pe partea nedominantă."},
    "Sală / forță": {"forta_jos": "Adâncimea la genuflexiune contează: lucrează mobilitatea înainte să crești greutatea."},
}


def lin(v, bad, good):
    if v is None:
        return None
    return float(np.clip((v - bad) / (good - bad) * 100, 0, 100))


def avg(vals):
    vals = [v for v in vals if v is not None]
    return float(np.mean(vals)) if vals else None


def area_scores(r, sport, sex):
    """r = toate rezultatele masurate. Intoarce scorul 0-100 pe fiecare zona."""
    s = {}
    bf = (r.get("body_fat") or {}).get("procent")
    if bf is not None:
        lo, hi = SPORTS[sport]["bf"][0 if sex == "M" else 1]
        dist = max(lo - bf, bf - hi, 0)          # cat de departe e de intervalul sportului
        s["compozitie"] = lin(dist, 10, 0)
    else:
        s["compozitie"] = None
    s["cardio"] = avg([lin(r.get("puls_repaus"), 90, 50), lin(r.get("scadere_puls"), 6, 30)])
    s["recuperare"] = lin(r.get("hrv"), 15, 70)
    p = r.get("flotari") or {}
    t = p.get("tempo") or {}
    s["forta_sus"] = avg([lin(p.get("repetari"), 0, 5), lin(p.get("cot_min_mediu"), 120, 85),
                          lin(t.get("urcare"), 2.5, 1.0)]) if p else None
    # fara genuflexiuni in test: zona picioarelor nu se masoara (apare "—")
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
