"""
The AI coach: receives the measurements and the rule-based recommendations
and explains them to the athlete, for the chosen sport.

Uses Claude if the ANTHROPIC_API_KEY environment variable is set.
Without a key (or without internet) it builds a text from rules.
"""
import json
import os

MODEL = os.environ.get("AI_MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = """You are the virtual coach of a sports assessment station.
You receive the athlete's profile, values measured before, during and after a short
effort (5 push-ups): PPG heart rate, R-R intervals, EMG, body scan, push-up tempo,
progress compared with the previous assessment (if any), the calorie recommendation
and the areas to improve, already calculated with fixed rules for the chosen sport.

Write in English, in terms an amateur athlete understands, at most 190 words:
**In short:** one sentence on how they measure up to the demands of the sport.
**Compared with last time:** 1-2 points (skip this if it is the first assessment).
**Where to work:** 2-3 points, each tied to a concrete value and with an exercise.
**First step this week:** one concrete action.

Rules: do not change the scores, areas or calories you received and do not give any
nutrition figures other than the ones you received. Do not make medical diagnoses.
Body fat is a rough estimate: do not dwell on it. If the athlete is under 18, do not
talk about losing weight. End with a short sentence saying the values are indicative."""


def _round(x):
    if isinstance(x, float):
        return round(x, 1)
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()
                if not hasattr(v, "shape") and (not isinstance(v, list) or len(v) < 20)}
    if isinstance(x, (list, tuple)):
        return [_round(v) for v in x]
    return x


def explain(profile, results, sport, recs):
    data = _round({
        "sport": sport,
        "sportiv": {k: profile.get(k) for k in ("sex", "varsta", "inaltime", "greutate")},
        "masuratori": {k: v for k, v in results.items()
                       if k not in ("rr_ms", "evolutie", "nutritie", "emg_envelope")},
        "recomandari_calculate": recs,
        "evolutie_fata_de_data_trecuta": results.get("evolutie"),
        "recomandare_calorica": results.get("nutritie"),
    })
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            msg = anthropic.Anthropic().messages.create(
                model=MODEL, max_tokens=700, system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": json.dumps(data, ensure_ascii=False, default=str)}],
            )
            return msg.content[0].text, f"Claude ({MODEL})"
        except Exception as e:
            print("AI unavailable, using the local explanation:", e)
    return _local(recs, sport), "local explanation (no AI)"


def _local(recs, sport):
    lines = []
    fit = recs.get("potrivire")
    if fit is not None:
        level = "very well" if fit >= 75 else "well, with room to improve" if fit >= 55 else "just getting started"
        lines.append(f"**In short:** for {sport.lower()} you are doing {level} (fit {fit:.0f}/100).")
    if recs.get("puncte_forte"):
        lines.append("**What you do well:** " + ", ".join(recs["puncte_forte"]).lower() + ".")
    if recs.get("de_imbunatatit"):
        items = "\n".join(f"- **{r['zona']}** ({r['scor']:.0f}/100): {r['sfat']}"
                          for r in recs["de_imbunatatit"])
        lines.append("**Where to work:**\n\n" + items)
        lines.append(f"**First step this week:** {recs['de_imbunatatit'][0]['sfat']}")
    lines.append("*The values are indicative and do not replace a medical check-up.*")
    return "\n\n".join(lines)
