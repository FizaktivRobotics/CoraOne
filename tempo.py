"""
Push-up tempo and suggestions for improving it.

Tempo notation has 4 numbers, in seconds:  down - bottom - up - top
For controlled push-ups, a target often used in training is 2-0-1-0:
2 s controlled descent, no pause at the bottom, up in ~1 s, no pause at the top.
The thresholds below are indicative, for a prototype.
"""

TARGET = {"coborare": 2.0, "jos": 0.0, "urcare": 1.0, "sus": 0.0}

# sports where explosive strength (a fast push up) matters more
EXPLOSIVE = {"Boxing / martial arts", "Sprint / athletics", "Volleyball", "Basketball", "Tennis"}


def notation(t):
    f = lambda v: "—" if v is None else f"{v:.1f}"
    return f"{f(t['coborare'])} – {f(t['jos'])} – {f(t['urcare'])} – {f(t.get('sus'))}"


def score(t):
    """0-100: how close it is to a controlled, steady tempo."""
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
    """A list of concrete suggestions, the most important first."""
    if not t:
        return ["The repetitions could not be analysed: side towards the camera, whole body in frame."]
    out = []
    if t["coborare"] < 1.0:
        out.append(f"**The descent is too fast** ({t['coborare']:.1f} s). Lower yourself under control, in ~2 seconds: "
                   "the muscles work harder and your shoulders are protected. Count “one-two” in your head on the way down.")
    elif t["coborare"] > 3.5:
        out.append(f"**The descent is very slow** ({t['coborare']:.1f} s). Good for control, but for "
                   "a normal set aim for ~2 seconds, so you can do more quality repetitions.")
    if t["jos"] > 1.0:
        out.append(f"**You stay at the bottom too long** ({t['jos']:.1f} s). A long pause at the bottom usually means "
                   "a lack of strength when starting the push. Practise push-ups with a short controlled pause (0.5 s), then push up straight away.")
    elif t["jos"] < 0.1 and t["coborare"] < 0.8:
        out.append("**You bounce at the bottom.** You are using elasticity, not your muscles. Stop the movement for a moment at the bottom, "
                   "without touching the floor with your chest.")
    if t["urcare"] > 1.8:
        tip = ("knee push-ups or push-ups with your hands on a bench, to work on pushing speed"
               if t["urcare"] > 2.5 else "short sets of 3–5 push-ups, pushed as fast as possible")
        out.append(f"**The push up is slow** ({t['urcare']:.1f} s): a sign of insufficient strength or fatigue. "
                   f"Try {tip}.")
    elif sport in EXPLOSIVE and t["urcare"] > 0.9:
        out.append(f"For {sport.lower()} explosiveness matters: push up faster "
                   f"(now {t['urcare']:.1f} s, target under 0.8 s), while keeping the descent controlled.")
    if t["cv"] > 0.20:
        out.append(f"**The rhythm is not steady** (variation {t['cv'] * 100:.0f}%). Keep the same tempo on every "
                   "repetition; a metronome can help (for example 60 beats per minute: 2 beats down, 1 up).")
    if t["incetinire"] > 1.3:
        out.append(f"**The last repetitions are {(t['incetinire'] - 1) * 100:.0f}% slower** than the first: "
                   "you tire quickly. Increase volume gradually (for example 3 sets, +1 repetition per week).")
    if t.get("sus") is not None and t["sus"] > 2.0:
        out.append(f"**Long pauses at the top** ({t['sus']:.1f} s). For endurance, try to link the repetitions "
                   "without resting at the top.")
    if not out:
        out.append("Your tempo is controlled and steady. Next step: keep the tempo and increase the number of repetitions.")
    return out
