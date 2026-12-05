"""
Tot ce tine de camera: MediaPipe Pose (puncte pe corp + silueta),
scanarea corporala la 360 de grade si numararea flotarilor / genuflexiunilor.
"""
import math
import os
import urllib.request

import cv2
import numpy as np

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
             "pose_landmarker_full/float16/latest/pose_landmarker_full.task")
MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "pose_landmarker_full.task")

# indecsii punctelor MediaPipe
NOSE, MOUTH_L, MOUTH_R = 0, 9, 10
L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 11, 12, 13, 14, 15, 16
L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK = 23, 24, 25, 26, 27, 28
CONNECTIONS = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24),
               (23, 24), (23, 25), (25, 27), (24, 26), (26, 28), (27, 31), (28, 32),
               (0, 11), (0, 12)]


def ensure_model():
    if not os.path.exists(MODEL_PATH):
        os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
        print("Descarc modelul MediaPipe Pose (o singura data, ~9 MB)...")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    return MODEL_PATH


class PoseTracker:
    """Puncte pe corp (33) + masca siluetei, pentru fiecare cadru."""

    def __init__(self):
        import mediapipe as mp
        from mediapipe.tasks import python as mp_tasks
        from mediapipe.tasks.python import vision
        self.mp = mp
        options = vision.PoseLandmarkerOptions(
            base_options=mp_tasks.BaseOptions(model_asset_path=ensure_model()),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            output_segmentation_masks=True,
        )
        self.landmarker = vision.PoseLandmarker.create_from_options(options)
        self.last_ts = -1

    def process(self, frame_bgr, ts_ms):
        """Intoarce (puncte (33,4): x, y, z, vizibilitate) si masca (H, W) 0..1 - sau (None, None)."""
        ts_ms = max(int(ts_ms), self.last_ts + 1)
        self.last_ts = ts_ms
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        res = self.landmarker.detect_for_video(image, ts_ms)
        if not res.pose_landmarks:
            return None, None
        lms = np.array([[p.x, p.y, p.z, p.visibility] for p in res.pose_landmarks[0]])
        mask = res.segmentation_masks[0].numpy_view() if res.segmentation_masks else None
        if mask is not None and mask.ndim == 3:
            mask = mask[:, :, 0]
        return lms, mask


def draw_pose(frame, lms, color=(0, 220, 255)):
    if lms is None:
        return
    h, w = frame.shape[:2]
    pts = [(int(p[0] * w), int(p[1] * h)) for p in lms]
    for a, b in CONNECTIONS:
        if lms[a, 3] > 0.5 and lms[b, 3] > 0.5:
            cv2.line(frame, pts[a], pts[b], (255, 255, 255), 2, cv2.LINE_AA)
    for i in range(11, 29):
        if lms[i, 3] > 0.5:
            cv2.circle(frame, pts[i], 5, color, -1, cv2.LINE_AA)


def draw_mask(frame, mask, color=(255, 170, 0)):
    """Coloreaza usor silueta, ca sa se vada ce 'scaneaza' programul."""
    if mask is None:
        return
    m = cv2.resize(mask, (frame.shape[1], frame.shape[0])) > 0.5
    overlay = frame.copy()
    overlay[m] = color
    cv2.addWeighted(overlay, 0.25, frame, 0.75, 0, frame)


def angle(a, b, c):
    """Unghiul din punctul b (grade), intre b->a si b->c, in planul imaginii."""
    v1, v2 = a[:2] - b[:2], c[:2] - b[:2]
    cos = np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9)
    return float(np.degrees(np.arccos(np.clip(cos, -1, 1))))


# ============================================================================
#  Scanarea corporala la 360 de grade
# ============================================================================
def ellipse_circumference(width, depth):
    """Circumferinta aproximata dintr-o latime (fata) si o adancime (profil) - Ramanujan."""
    a, b = width / 2, depth / 2
    return math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))


class BodyScanner:
    """
    Sportivul sta in picioare, cu bratele usor departate (forma de A), si se
    roteste incet 360 de grade. Din vederea din fata masuram latimile, din profil
    adancimile; din amandoua estimam circumferintele (gat, piept, talie, solduri).
    Scara (pixeli -> cm) vine din inaltimea introdusa de sportiv.
    """

    LEVELS = ("gat", "piept", "talie", "solduri")

    def __init__(self):
        self.frames = []
        self.max_span = 1e-6
        self.seen_front = False
        self.seen_side = False

    @staticmethod
    def _run_width(row, cx):
        """Latimea bucatii continue de silueta care contine centrul corpului (fara brate)."""
        on = np.flatnonzero(row)
        if len(on) == 0:
            return None
        cx = int(np.clip(cx, 0, len(row) - 1))
        if not row[cx]:
            cx = int(on[np.argmin(np.abs(on - cx))])
        left = cx
        while left > 0 and row[left - 1]:
            left -= 1
        right = cx
        while right < len(row) - 1 and row[right + 1]:
            right += 1
        return right - left + 1

    def update(self, lms, mask):
        if lms is None or mask is None:
            return None
        if lms[L_SH, 3] < 0.4 or lms[R_SH, 3] < 0.4 or lms[L_HIP, 3] < 0.4 or lms[R_HIP, 3] < 0.4:
            return None
        h, w = mask.shape[:2]
        binm = mask > 0.5
        rows = np.flatnonzero(binm.any(axis=1))
        if len(rows) < h * 0.3:
            return None
        pix_height = rows[-1] - rows[0]

        sh_y = (lms[L_SH, 1] + lms[R_SH, 1]) / 2
        hip_y = (lms[L_HIP, 1] + lms[R_HIP, 1]) / 2
        knee_y = (lms[L_KNEE, 1] + lms[R_KNEE, 1]) / 2
        mouth_y = (lms[MOUTH_L, 1] + lms[MOUTH_R, 1]) / 2
        cx = (lms[L_HIP, 0] + lms[R_HIP, 0]) / 2 * w
        levels_y = {
            "gat": sh_y - 0.4 * (sh_y - mouth_y),
            "piept": sh_y + 0.25 * (hip_y - sh_y),
            "talie": sh_y + 0.70 * (hip_y - sh_y),
            "solduri": hip_y + 0.12 * (knee_y - hip_y),
        }
        widths = {}
        for name, y in levels_y.items():
            r = int(np.clip(y * h, 0, h - 1))
            widths[name] = self._run_width(binm[r], cx)

        span = abs(lms[L_SH, 0] - lms[R_SH, 0])
        self.max_span = max(self.max_span, span)
        ratio = span / self.max_span
        self.seen_front |= ratio > 0.9 and len(self.frames) > 5
        self.seen_side |= ratio < 0.45
        self.frames.append({
            "span": span, "pix_height": pix_height, "widths": widths,
            "sh_tilt": math.degrees(math.atan2(lms[R_SH, 1] - lms[L_SH, 1],
                                               abs(lms[R_SH, 0] - lms[L_SH, 0]) + 1e-6)) * (h / w),
            "hip_tilt": math.degrees(math.atan2(lms[R_HIP, 1] - lms[L_HIP, 1],
                                                abs(lms[R_HIP, 0] - lms[L_HIP, 0]) + 1e-6)) * (h / w),
            "sh_px": span * w,
        })
        return ratio

    def coverage_ok(self):
        return self.seen_front and self.seen_side

    def summary(self, height_cm):
        if len(self.frames) < 10 or not height_cm:
            return None
        spans = np.array([f["span"] for f in self.frames])
        front = [f for f in self.frames if f["span"] >= 0.85 * spans.max()]
        side = [f for f in self.frames if f["span"] <= 0.45 * spans.max()]
        if len(front) < 3:
            return None
        scale = height_cm / float(np.median([f["pix_height"] for f in front]))   # cm pe pixel

        out = {"scara_cm_pe_px": scale, "profil_vazut": len(side) >= 3}
        for lvl in self.LEVELS:
            fw = [f["widths"][lvl] for f in front if f["widths"][lvl]]
            sd = [f["widths"][lvl] for f in side if f["widths"][lvl]]
            if not fw:
                continue
            width_cm = float(np.median(fw)) * scale
            # fara profil, folosim un raport tipic adancime/latime
            depth_cm = float(np.median(sd)) * scale if sd else width_cm * 0.72
            out[f"{lvl}_latime_cm"] = width_cm
            out[f"{lvl}_adancime_cm"] = depth_cm
            out[f"{lvl}_circ_cm"] = ellipse_circumference(width_cm, depth_cm)

        out["umeri_latime_cm"] = float(np.median([f["sh_px"] for f in front])) * scale
        if "solduri_latime_cm" in out:
            out["raport_umeri_solduri"] = out["umeri_latime_cm"] / out["solduri_latime_cm"]
        out["inclinare_umeri_grade"] = float(np.median([f["sh_tilt"] for f in front]))
        out["inclinare_bazin_grade"] = float(np.median([f["hip_tilt"] for f in front]))
        if "talie_circ_cm" in out:
            out["talie_pe_inaltime"] = out["talie_circ_cm"] / height_cm
        return out


# ============================================================================
#  Exercitii: flotari (din profil) si genuflexiuni (din fata)
# ============================================================================
class PushupCounter:
    """
    Flotari filmate din profil. Pentru fiecare repetare masuram si TEMPOUL:
      coborare (excentric) -> jos (pauza) -> urcare (concentric) -> sus (pauza)
    Cotul: sus > 150 de grade; o repetare e completa daca trece sub 110.
    """

    TOP, DOWN_REQ = 150, 110

    def __init__(self):
        self.state = "top"
        self.frames = []
        self.reached = False
        self.reps = []
        self.partial = 0
        self.last_end = None
        self.feedback = ""
        self.level = 0.0     # 0 = sus, 1 = jos (folosit de simulator si de bara de pe ecran)

    def update(self, lms, t):
        if lms is None:
            return
        left = lms[[L_SH, L_EL, L_WR, L_HIP, L_ANK], 3].mean()
        right = lms[[R_SH, R_EL, R_WR, R_HIP, R_ANK], 3].mean()
        sh, el, wr, hip, ank = ((L_SH, L_EL, L_WR, L_HIP, L_ANK) if left >= right
                                else (R_SH, R_EL, R_WR, R_HIP, R_ANK))
        if max(left, right) < 0.5:
            self.feedback = "Intoarce-te cu lateralul spre camera"
            return
        elbow = angle(lms[sh], lms[el], lms[wr])
        body = angle(lms[sh], lms[hip], lms[ank])      # 180 = corp drept
        self.level = float(np.clip((160 - elbow) / 70, 0, 1))

        if self.state == "top":
            if elbow < self.TOP:                        # a inceput coborarea
                self.state = "move"
                self.frames = [(t, elbow, body)]
                self.reached = elbow < self.DOWN_REQ
        else:
            self.frames.append((t, elbow, body))
            self.reached |= elbow < self.DOWN_REQ
            if elbow > self.TOP:                        # a revenit sus
                if self.reached:
                    self._finish_rep(t)
                else:
                    self.partial += 1
                    self.feedback = "Repetare incompleta: coboara pana la ~90 de grade"
                self.state = "top"
                self.last_end = t

    def _finish_rep(self, t_end):
        ts = np.array([f[0] for f in self.frames])
        el = np.array([f[1] for f in self.frames])
        bd = np.array([f[2] for f in self.frames])
        e_min = float(el.min())
        bottom = np.flatnonzero(el <= e_min + 10)      # zona de jos: in 10 grade de minim
        b0, b1 = ts[bottom[0]], ts[bottom[-1]]
        rep = {
            "cot_min": e_min,
            "corp_min": float(bd.min()),
            "coborare": float(b0 - ts[0]),
            "jos": float(b1 - b0),
            "urcare": float(t_end - b1),
            "sus": float(ts[0] - self.last_end) if self.last_end is not None else None,
            "durata": float(t_end - ts[0]),
        }
        self.reps.append(rep)
        if rep["corp_min"] < 160:
            self.feedback = "Tine corpul drept (soldurile cad)"
        elif rep["cot_min"] > 95:
            self.feedback = "Coboara mai jos"
        elif rep["coborare"] < 0.8:
            self.feedback = "Coboara mai controlat"
        else:
            self.feedback = "Bine!"

    def summary(self):
        if not self.reps:
            return {"repetari": 0, "partiale": self.partial} if self.partial else None
        a = lambda k: np.array([r[k] for r in self.reps if r[k] is not None], dtype=float)
        dur = a("durata")
        half = max(1, len(dur) // 2)
        sus = a("sus")
        return {
            "repetari": len(self.reps),
            "partiale": self.partial,
            "cot_min_mediu": float(a("cot_min").mean()),
            "corp_drept_min": float(a("corp_min").mean()),
            "tempo": {
                "coborare": float(a("coborare").mean()),
                "jos": float(a("jos").mean()),
                "urcare": float(a("urcare").mean()),
                "sus": float(sus.mean()) if len(sus) else None,
                "durata_medie": float(dur.mean()),
                # cat de constant e ritmul: abaterea / media duratelor (0 = perfect constant)
                "cv": float(dur.std() / dur.mean()) if len(dur) > 1 else 0.0,
                # oboseala in tempo: ultimele repetari fata de primele (1 = la fel de repezi)
                "incetinire": float(dur[-half:].mean() / dur[:half].mean()) if len(dur) > 1 else 1.0,
                "per_repetare": self.reps,
            },
        }


class SquatCounter:
    """Genuflexiuni filmate din fata: adancime, genunchi spre interior, asimetrie."""

    def __init__(self):
        self.hip_hist, self.knee_hist = [], []
        self.down = False
        self.cur = None
        self.reps = []
        self.feedback = ""
        self.level = 0.0

    def update(self, lms, t):
        lower = [L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK]
        if lms is None or not np.all(lms[lower, 3] > 0.5):
            self.feedback = "Fata spre camera, tot corpul in cadru"
            return
        hip_y = (lms[L_HIP, 1] + lms[R_HIP, 1]) / 2
        knee_y = (lms[L_KNEE, 1] + lms[R_KNEE, 1]) / 2
        self.hip_hist = (self.hip_hist + [hip_y])[-150:]
        self.knee_hist = (self.knee_hist + [knee_y])[-150:]
        hip_stand = np.percentile(self.hip_hist, 5)
        thigh = np.median(self.knee_hist) - hip_stand
        if thigh < 0.03:
            return
        depth = (hip_y - hip_stand) / thigh
        self.level = float(np.clip(depth, 0, 1))
        hip_w = abs(lms[L_HIP, 0] - lms[R_HIP, 0]) + 1e-6
        ankle_w = abs(lms[L_ANK, 0] - lms[R_ANK, 0]) + 1e-6
        m = {
            "adancime": depth,
            "genunchi_glezne": abs(lms[L_KNEE, 0] - lms[R_KNEE, 0]) / ankle_w,
            "asimetrie": abs(lms[L_HIP, 1] - lms[R_HIP, 1]) / hip_w,
        }
        if depth > 0.45:
            if not self.down or m["adancime"] > self.cur["adancime"]:
                self.cur = m
            self.down = True
        elif depth < 0.15 and self.down:
            self.down = False
            self.reps.append(self.cur)
            r = self.cur
            if r["genunchi_glezne"] < 0.8:
                self.feedback = "Impinge genunchii in afara!"
            elif r["adancime"] < 0.6:
                self.feedback = "Coboara mai jos"
            elif r["asimetrie"] > 0.15:
                self.feedback = "Greutatea egal pe ambele picioare"
            else:
                self.feedback = "Bine!"

    def summary(self):
        if not self.reps:
            return None
        a = lambda k: np.array([r[k] for r in self.reps])
        return {
            "repetari": len(self.reps),
            "adancime_medie": float(a("adancime").mean()),
            "genunchi_glezne_min": float(a("genunchi_glezne").min()),
            "asimetrie_pct": float(a("asimetrie").mean() * 100),
        }


# ============================================================================
#  Date false pentru --no-camera (ca aplicatia sa poata fi testata fara camera)
# ============================================================================
class FakeCamera:
    """Deseneaza o silueta simpla si intoarce puncte + masca, ca MediaPipe."""

    W, H = 640, 480

    def __init__(self):
        self.mode = "idle"
        self.t0 = 0.0

    def set_mode(self, mode, t):
        self.mode, self.t0 = mode, t

    def frame(self, t):
        img = np.full((self.H, self.W, 3), 30, np.uint8)
        lms, mask = None, None
        dt = t - self.t0
        if self.mode == "scan":
            lms, mask = self._scan(dt)
        elif self.mode == "pushups":
            lms = self._pushup(dt)
        elif self.mode == "squats":
            lms = self._squat(dt)
        if mask is not None:
            img[mask > 0.5] = (90, 90, 90)
        return img, lms, mask

    def _scan(self, dt):
        th = 2 * math.pi * dt / 14.0                 # o rotatie in 14 s
        c, s = abs(math.cos(th)), abs(math.sin(th))
        mask = np.zeros((self.H, self.W), np.float32)
        px = 400 / 178                               # persoana de 178 cm = 400 px
        cx, y0 = 320, 40
        dims = {  # (latime, adancime) in cm, la inaltimea data in cm de la crestet
            12: (17, 19), 24: (12, 12), 38: (36, 24), 68: (30, 21), 88: (35, 25), 105: (15, 15),
            140: (11, 11), 176: (10, 22),
        }
        keys = sorted(dims)
        for row in range(y0, y0 + 400):
            hcm = (row - y0) / px
            wd = [np.interp(hcm, keys, [dims[k][i] for k in keys]) for i in (0, 1)]
            half = 0.5 * px * math.hypot(wd[0] * c, wd[1] * s)
            if hcm > 92:                              # picioarele: doua bucati
                gap = 4 * px * c
                mask[row, int(cx - gap - half / 2):int(cx - gap + half / 2)] = 1
                mask[row, int(cx + gap - half / 2):int(cx + gap + half / 2)] = 1
            else:
                mask[row, int(cx - half):int(cx + half)] = 1
        lms = np.zeros((33, 4))
        def put(i, hcm, xoff_cm, z):
            lms[i] = ((cx + xoff_cm * px * math.cos(th)) / self.W, (y0 + hcm * px) / self.H, z, 1.0)
        put(MOUTH_L, 18, 2, 0); put(MOUTH_R, 18, -2, 0)
        put(L_SH, 30, 18, 0); put(R_SH, 30, -18, 0)
        put(L_HIP, 84, 9, 0); put(R_HIP, 84, -9, 0)
        put(L_KNEE, 128, 6, 0); put(R_KNEE, 128, -6, 0)
        put(L_ANK, 170, 6, 0); put(R_ANK, 170, -6, 0)
        return lms, mask

    def _pushup(self, dt):
        ph = 2 * math.pi * (dt / 2.0 - 0.04 * dt * dt / 4.0)          # se incetineste usor
        e = 165 - 85 * (1 - math.cos(ph)) / 2                           # unghiul cotului
        # bratul si antebratul de aceeasi lungime L; cotul pus astfel incat unghiul sa fie e
        L, h = 0.13, math.radians(e / 2)
        wr = (0.36, 0.80)
        sh = (0.36, 0.80 - 2 * L * math.sin(h))
        el = (0.36 - L * math.cos(h), (sh[1] + wr[1]) / 2)
        hip = (0.62, (sh[1] + 0.80) / 2 + 0.02)
        lms = np.zeros((33, 4))
        for i, p in {L_SH: sh, L_EL: el, L_WR: wr, L_HIP: hip,
                     L_KNEE: (0.75, (hip[1] + 0.80) / 2), L_ANK: (0.88, 0.80)}.items():
            lms[i] = (p[0], p[1], 0, 1.0)
        return lms

    def _squat(self, dt):
        d = (1 - math.cos(2 * math.pi * dt / 2.4)) / 2 * 0.9
        lms = np.zeros((33, 4))
        hip_y = 0.50 + 0.16 * d
        for i, (x, y) in {11: (0.42, hip_y - 0.25), 12: (0.58, hip_y - 0.25),
                          23: (0.45, hip_y), 24: (0.55, hip_y + 0.01 * d),
                          25: (0.44 + 0.015 * d, 0.67), 26: (0.56 - 0.015 * d, 0.67),
                          27: (0.43, 0.86), 28: (0.57, 0.86)}.items():
            lms[i] = (x, y, 0.0, 1.0)
        return lms
