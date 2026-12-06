"""Athlete profiles, linked to the RFID card. Saved in data/sportivi.json."""
import json
import os

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "sportivi.json")

# Sport names saved by the earlier (Romanian) version of the app -> current names,
# so that profiles and sessions recorded before the translation keep working.
LEGACY_SPORTS = {
    "Fotbal": "Football",
    "Baschet": "Basketball",
    "Alergare de fond / maraton": "Distance running / marathon",
    "Sprint / atletism": "Sprint / athletics",
    "Înot": "Swimming",
    "Box / arte marțiale": "Boxing / martial arts",
    "Ciclism": "Cycling",
    "Tenis": "Tennis",
    "Volei": "Volleyball",
    "Sală / forță": "Gym / strength",
}


def _sport(name):
    return LEGACY_SPORTS.get(name, name)


def _normalize(data):
    for p in data.values():
        if "sport" in p:
            p["sport"] = _sport(p["sport"])
        for s in p.get("sesiuni") or []:
            if "sport" in s:
                s["sport"] = _sport(s["sport"])
        if isinstance(p.get("ultimul_rezultat"), dict) and "sport" in p["ultimul_rezultat"]:
            p["ultimul_rezultat"]["sport"] = _sport(p["ultimul_rezultat"]["sport"])
    return data


def _load_all():
    if not os.path.exists(DATA_FILE):
        return {}
    with open(DATA_FILE, encoding="utf-8") as f:
        return _normalize(json.load(f))


def _save_all(data):
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, DATA_FILE)


def get(uid):
    return _load_all().get(uid)


def save(uid, profile):
    data = _load_all()
    old = data.get(uid, {})
    profile.setdefault("sesiuni", old.get("sesiuni", []))
    profile["uid"] = uid
    data[uid] = profile
    _save_all(data)


def last_session(uid):
    p = get(uid) or {}
    s = p.get("sesiuni") or []
    return s[-1] if s else None


def add_session(uid, record):
    """record = progress.session_record(...): the values compared next time."""
    data = _load_all()
    if uid not in data:
        return
    data[uid].setdefault("sesiuni", []).append(record)
    _save_all(data)


def set_latest(uid, summary):
    """The latest full result (for the phone app)."""
    data = _load_all()
    if uid not in data:
        return
    data[uid]["ultimul_rezultat"] = summary
    _save_all(data)
