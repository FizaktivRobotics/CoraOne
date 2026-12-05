"""
Tempoul flotarilor si sugestii pentru imbunatatirea lui.

Notatia tempo are 4 numere, in secunde:  coborare - jos - urcare - sus
Pentru flotari controlate, o tinta des folosita la antrenament e 2-0-1-0:
2 s coborare controlata, fara pauza jos, urcare in ~1 s, fara pauza sus.
Pragurile de mai jos sunt orientative, pentru un prototip.
"""

TARGET = {"coborare": 2.0, "jos": 0.0, "urcare": 1.0, "sus": 0.0}

# sporturile in care conteaza mai mult forta explozivei (urcare rapida)
EXPLOSIVE = {"Box / arte marțiale", "Sprint / atletism", "Volei", "Baschet", "Tenis"}


def notation(t):
    f = lambda v: "—" if v is None else f"{v:.1f}"
    return f"{f(t['coborare'])} – {f(t['jos'])} – {f(t['urcare'])} – {f(t.get('sus'))}"


def score(t):
    """0-100: cat de aproape e de un tempo controlat si constant."""
    if not t:
        return None
    pts = []
    pts.append(max(0, 100 - abs(t["coborare"] - TARGET["coborare"]) * 50))
    pts.append(max(0, 100 - max(t["jos"] - 0.5, 0) * 80))
    pts.append(max(0, 100 - max(t["urcare"] - 1.2, 0) * 60))
    pts.append(max(0, 100 - max(t["cv"] - 0.10, 0) * 300))
    pts.append(max(0, 100 - max(t["incetinire"] - 1.15, 0) * 150))
    return sum(pts) / len(pts)


def suggestions(t, sport=None):
    """Lista de sugestii concrete, cele mai importante primele."""
    if not t:
        return ["Nu s-au putut analiza repetarile: lateralul spre camera, tot corpul in cadru."]
    out = []
    if t["coborare"] < 1.0:
        out.append(f"**Coborârea e prea rapidă** ({t['coborare']:.1f} s). Coboară controlat, în ~2 secunde: "
                   "mușchii lucrează mai mult și umerii sunt protejați. Numără în gând „unu-doi” la coborâre.")
    elif t["coborare"] > 3.5:
        out.append(f"**Coborârea e foarte lentă** ({t['coborare']:.1f} s). E bine pentru control, dar pentru "
                   "un set normal țintește ~2 secunde, ca să poți face mai multe repetări de calitate.")
    if t["jos"] > 1.0:
        out.append(f"**Stai prea mult jos** ({t['jos']:.1f} s). Pauza lungă jos înseamnă de obicei lipsă de forță "
                   "la pornirea urcării. Lucrează flotări cu pauză scurtă controlată (0.5 s) și apoi urcă imediat.")
    elif t["jos"] < 0.1 and t["coborare"] < 0.8:
        out.append("**Ricoșezi jos.** Folosești elasticitatea, nu mușchii. Oprește mișcarea o clipă jos, "
                   "fără să atingi pământul cu pieptul.")
    if t["urcare"] > 1.8:
        tip = ("flotări pe genunchi sau cu mâinile pe o bancă, ca să lucrezi viteza de urcare"
               if t["urcare"] > 2.5 else "seturi scurte, de 3–5 flotări, împinse cât mai rapid")
        out.append(f"**Urcarea e lentă** ({t['urcare']:.1f} s): semn de forță insuficientă sau de oboseală. "
                   f"Încearcă {tip}.")
    elif sport in EXPLOSIVE and t["urcare"] > 0.9:
        out.append(f"Pentru {sport.lower()} contează explozia: împinge mai rapid la urcare "
                   f"(acum {t['urcare']:.1f} s, țintă sub 0.8 s), păstrând coborârea controlată.")
    if t["cv"] > 0.20:
        out.append(f"**Ritmul nu e constant** (variație {t['cv'] * 100:.0f}%). Păstrează același tempo la fiecare "
                   "repetare; te poate ajuta un metronom (de exemplu 60 de bătăi pe minut: 2 bătăi jos, 1 sus).")
    if t["incetinire"] > 1.3:
        out.append(f"**Ultimele repetări sunt cu {(t['incetinire'] - 1) * 100:.0f}% mai lente** decât primele: "
                   "obosești repede. Crește volumul treptat (de exemplu 3 serii, +1 repetare pe săptămână).")
    if t.get("sus") is not None and t["sus"] > 2.0:
        out.append(f"**Pauze lungi sus** ({t['sus']:.1f} s). Pentru rezistență, încearcă să legi repetările "
                   "fără să te odihnești sus.")
    if not out:
        out.append("Tempoul e controlat și constant. Pasul următor: menține tempoul și crește numărul de repetări.")
    return out
