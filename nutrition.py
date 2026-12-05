"""
Recomandarea calorica: mentinere, deficit sau surplus, in functie de analiza fizica.

- Metabolismul bazal (BMR) cu formula Mifflin-St Jeor.
- Necesarul zilnic (TDEE) = BMR x factorul de activitate (antrenamente pe saptamana).
- Body fat-ul estimat se compara cu intervalul orientativ al sportului ales:
    peste interval -> deficit moderat (cel mult 15% sau 500 kcal, niciodata sub BMR)
    sub interval   -> surplus moderat (cel mult 10% sau 400 kcal)
    in interval    -> mentinere
- Sub 18 ani: NU propunem deficit; doar necesarul de mentinere si sfatul de a discuta
  cu un medic sau nutritionist inainte de orice schimbare.

Toate valorile sunt estimari. Body fat-ul din scanare are o eroare de cateva procente.
"""


def bmr(sex, weight, height, age):
    base = 10 * weight + 6.25 * height - 5 * age
    return base + 5 if sex == "M" else base - 161


def activity(per_week):
    if per_week <= 0:
        return 1.2, "sedentar"
    if per_week <= 2:
        return 1.375, "ușor activ (1–2 antrenamente/săpt.)"
    if per_week <= 4:
        return 1.55, "moderat activ (3–4 antrenamente/săpt.)"
    if per_week <= 6:
        return 1.725, "foarte activ (5–6 antrenamente/săpt.)"
    return 1.9, "extrem de activ (7+ antrenamente/săpt.)"


def r50(x):
    return int(round(x / 50.0) * 50)


def plan(profile, bf, bf_range):
    """bf = rezultatul din body_fat.estimate (sau None); bf_range = (min, max) pentru sport."""
    w, h, age, sex = profile.get("greutate"), profile.get("inaltime"), profile.get("varsta"), profile.get("sex", "M")
    if not (w and h and age):
        return {"ok": False, "motiv": "Introdu greutatea în profil ca să putem calcula necesarul caloric."}
    b = bmr(sex, w, h, age)
    factor, level = activity(profile.get("antrenamente", 3))
    tdee = b * factor
    pct = (bf or {}).get("procent")
    lo, hi = bf_range
    why = []

    if age < 18:
        goal, kcal = "mentinere", tdee
        why.append("Sub 18 ani corpul e încă în creștere, așa că nu recomandăm deficit caloric. "
                   "Pentru orice schimbare de alimentație, discută cu un medic sau nutriționist.")
    elif pct is None:
        goal, kcal = "mentinere", tdee
        why.append("Body fat-ul nu a putut fi estimat, așa că recomandăm menținerea.")
    elif pct > hi + 1:
        deficit = min(0.15 * tdee, 500)
        goal, kcal = "deficit", max(tdee - deficit, b)
        why.append(f"Body fat estimat {pct:.0f}%, peste intervalul orientativ al sportului ({lo}–{hi}%). "
                   "Un deficit moderat reduce grăsimea fără să pierzi multă masă musculară.")
    elif pct < lo - 1 or (bf or {}).get("categorie") == "foarte scăzut":
        surplus = min(0.10 * tdee, 400)
        goal, kcal = "surplus", tdee + surplus
        why.append(f"Body fat estimat {pct:.0f}%, sub intervalul orientativ al sportului ({lo}–{hi}%). "
                   "Un surplus mic, împreună cu antrenament de forță, ajută la recuperare și masă musculară.")
    else:
        goal, kcal = "mentinere", tdee
        why.append(f"Body fat estimat {pct:.0f}%, în intervalul orientativ al sportului ({lo}–{hi}%). "
                   "Menține aportul și concentrează-te pe performanță.")

    return {
        "ok": True,
        "bmr": r50(b),
        "tdee": r50(tdee),
        "activitate": level,
        "obiectiv": goal,
        "kcal": r50(kcal),
        "diferenta": r50(kcal - tdee),
        "proteine_g": (round(1.4 * w), round(2.0 * w)),
        "motive": why,
    }
