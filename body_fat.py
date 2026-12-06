"""
Estimation of the body fat percentage. It is ONLY AN APPROXIMATION.

We use two methods and average them:
  1. US Navy method: height + neck and waist circumference (+ hips for women).
     The circumferences come from what the athlete enters or, if missing, from the scan.
  2. Deurenberg formula: from BMI (height + weight), age and sex.
"""
import math


def navy(sex, height_cm, waist_cm, neck_cm, hip_cm=None):
    try:
        if sex == "M":
            return 495 / (1.0324 - 0.19077 * math.log10(waist_cm - neck_cm)
                          + 0.15456 * math.log10(height_cm)) - 450
        if hip_cm is None:
            return None
        return 495 / (1.29579 - 0.35004 * math.log10(waist_cm + hip_cm - neck_cm)
                      + 0.22100 * math.log10(height_cm)) - 450
    except (ValueError, TypeError, ZeroDivisionError):
        return None


def deurenberg(sex, age, height_cm, weight_kg):
    if not (age and height_cm and weight_kg):
        return None
    bmi = weight_kg / (height_cm / 100) ** 2
    return 1.20 * bmi + 0.23 * age - 10.8 * (1 if sex == "M" else 0) - 5.4


# Indicative categories (from tables commonly used in fitness)
CATEGORIES = {
    "M": [(6, "very low"), (14, "athletic"), (18, "fitness"), (25, "average"), (100, "high")],
    "F": [(14, "very low"), (21, "athletic"), (25, "fitness"), (32, "average"), (100, "high")],
}


def category(sex, bf):
    for limit, name in CATEGORIES.get(sex, CATEGORIES["M"]):
        if bf < limit:
            return name
    return "high"


def estimate(profile, scan):
    """
    profile: the entered data (sex, age, height, weight, waist, neck, hips)
    scan: the scan result (estimated circumferences) or None
    """
    sex, h = profile.get("sex", "M"), profile.get("inaltime")
    scan = scan or {}
    waist = profile.get("talie") or scan.get("talie_circ_cm")
    neck = profile.get("gat") or scan.get("gat_circ_cm")
    hip = profile.get("solduri") or scan.get("solduri_circ_cm")
    src = "entered" if profile.get("talie") and profile.get("gat") else "from scan"

    values = {}
    if h and waist and neck and waist > neck:
        v = navy(sex, h, waist, neck, hip)
        if v is not None and 2 < v < 60:
            values[f"US Navy ({src})"] = v
    v = deurenberg(sex, profile.get("varsta"), h, profile.get("greutate"))
    if v is not None and 2 < v < 60:
        values["from BMI (Deurenberg)"] = v
    if not values:
        return None
    final = sum(values.values()) / len(values)
    lo, hi = min(values.values()), max(values.values())
    return {
        "procent": final,
        "interval": (min(lo, final - 3), max(hi, final + 3)),   # +-3% is the typical error
        "metode": values,
        "categorie": category(sex, final),
        "bmi": (profile["greutate"] / (h / 100) ** 2) if profile.get("greutate") and h else None,
    }
