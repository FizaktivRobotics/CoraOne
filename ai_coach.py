"""
Antrenorul AI: primeste masuratorile si recomandarile calculate dupa reguli
si le explica sportivului, pentru sportul ales.

Foloseste Claude daca exista variabila de mediu ANTHROPIC_API_KEY.
Fara cheie (sau fara internet) construieste un text din reguli.
"""
import json
import os

MODEL = os.environ.get("AI_MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = """Ești antrenorul virtual al unei stații de evaluare sportivă.
Primești profilul sportivului, valori măsurate înainte, în timpul și după un efort
scurt (5 flotări): puls PPG, intervale R-R, EMG, scanare corporală, tempoul flotărilor,
evoluția față de evaluarea anterioară (dacă există), recomandarea calorică și zonele
de îmbunătățit, calculate deja după reguli fixe pentru sportul ales.

Scrie în limba română, pe înțelesul unui sportiv amator, maximum 190 de cuvinte:
**Pe scurt:** o propoziție despre cum stă față de cerințele sportului.
**Față de data trecută:** 1-2 puncte (sari peste dacă e prima evaluare).
**Unde să lucrezi:** 2-3 puncte, fiecare legat de o valoare concretă și cu un exercițiu.
**Primul pas de săptămâna asta:** o acțiune concretă.

Reguli: nu schimba scorurile, zonele sau caloriile primite și nu da alte cifre de
nutriție decât cele primite. Nu pune diagnostice medicale. Body fat-ul e o estimare
aproximativă: nu insista pe el. Dacă sportivul are sub 18 ani, nu vorbi despre slăbit.
Încheie cu o propoziție scurtă că valorile sunt orientative."""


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
            print("AI indisponibil, folosesc explicatia locala:", e)
    return _local(recs, sport), "explicație locală (fără AI)"


def _local(recs, sport):
    lines = []
    fit = recs.get("potrivire")
    if fit is not None:
        level = "foarte bine" if fit >= 75 else "bine, cu loc de progres" if fit >= 55 else "la început de drum"
        lines.append(f"**Pe scurt:** pentru {sport.lower()} stai {level} (potrivire {fit:.0f}/100).")
    if recs.get("puncte_forte"):
        lines.append("**Ce faci bine:** " + ", ".join(recs["puncte_forte"]).lower() + ".")
    if recs.get("de_imbunatatit"):
        items = "\n".join(f"- **{r['zona']}** ({r['scor']:.0f}/100): {r['sfat']}"
                          for r in recs["de_imbunatatit"])
        lines.append("**Unde să lucrezi:**\n\n" + items)
        lines.append(f"**Primul pas de săptămâna asta:** {recs['de_imbunatatit'][0]['sfat']}")
    lines.append("*Valorile sunt orientative și nu înlocuiesc un control medical.*")
    return "\n\n".join(lines)
