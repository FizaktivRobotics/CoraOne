"""Profilurile sportivilor, legate de cardul RFID. Se salveaza in data/sportivi.json."""
import json
import os

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "sportivi.json")


def _load_all():
    if not os.path.exists(DATA_FILE):
        return {}
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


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
    """record = progress.session_record(...): valorile care se compara data viitoare."""
    data = _load_all()
    if uid not in data:
        return
    data[uid].setdefault("sesiuni", []).append(record)
    _save_all(data)


def set_latest(uid, summary):
    """Ultimul rezultat complet (pentru aplicatia de telefon)."""
    data = _load_all()
    if uid not in data:
        return
    data[uid]["ultimul_rezultat"] = summary
    _save_all(data)
