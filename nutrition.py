"""
Calorie recommendation: maintenance, deficit or surplus, based on the physical analysis.

- Basal metabolic rate (BMR) with the Mifflin-St Jeor formula.
- Daily needs (TDEE) = BMR x activity factor (training sessions per week).
- The estimated body fat is compared with the indicative range of the chosen sport:
    above the range -> moderate deficit (at most 15% or 500 kcal, never below BMR)
    below the range -> moderate surplus (at most 10% or 400 kcal)
    within range    -> maintenance
- Under 18: we do NOT suggest a deficit; only the maintenance needs and the advice to
  talk to a doctor or nutritionist before any change.

All values are estimates. Body fat from the scan has an error of a few percent.
"""


def bmr(sex, weight, height, age):
    base = 10 * weight + 6.25 * height - 5 * age
    return base + 5 if sex == "M" else base - 161


def activity(per_week):
    if per_week <= 0:
        return 1.2, "sedentary"
    if per_week <= 2:
        return 1.375, "lightly active (1–2 sessions/week)"
    if per_week <= 4:
        return 1.55, "moderately active (3–4 sessions/week)"
    if per_week <= 6:
        return 1.725, "very active (5–6 sessions/week)"
    return 1.9, "extremely active (7+ sessions/week)"


def r50(x):
    return int(round(x / 50.0) * 50)


def plan(profile, bf, bf_range):
    """bf = the result of body_fat.estimate (or None); bf_range = (min, max) for the sport."""
    w, h, age, sex = profile.get("greutate"), profile.get("inaltime"), profile.get("varsta"), profile.get("sex", "M")
    if not (w and h and age):
        return {"ok": False, "motiv": "Enter your weight in the profile so we can calculate your calorie needs."}
    b = bmr(sex, w, h, age)
    factor, level = activity(profile.get("antrenamente", 3))
    tdee = b * factor
    pct = (bf or {}).get("procent")
    lo, hi = bf_range
    why = []

    if age < 18:
        goal, kcal = "mentinere", tdee
        why.append("Under 18 the body is still growing, so we do not recommend a calorie deficit. "
                   "Talk to a doctor or nutritionist before any change to your diet.")
    elif pct is None:
        goal, kcal = "mentinere", tdee
        why.append("Body fat could not be estimated, so we recommend maintenance.")
    elif pct > hi + 1:
        deficit = min(0.15 * tdee, 500)
        goal, kcal = "deficit", max(tdee - deficit, b)
        why.append(f"Estimated body fat {pct:.0f}%, above the indicative range for the sport ({lo}–{hi}%). "
                   "A moderate deficit reduces fat without losing much muscle mass.")
    elif pct < lo - 1 or (bf or {}).get("categorie") == "very low":
        surplus = min(0.10 * tdee, 400)
        goal, kcal = "surplus", tdee + surplus
        why.append(f"Estimated body fat {pct:.0f}%, below the indicative range for the sport ({lo}–{hi}%). "
                   "A small surplus, together with strength training, helps recovery and muscle mass.")
    else:
        goal, kcal = "mentinere", tdee
        why.append(f"Estimated body fat {pct:.0f}%, within the indicative range for the sport ({lo}–{hi}%). "
                   "Keep your intake steady and focus on performance.")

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
