"""
Signal processing:
  - the heart sensor (optical pulse): heart rate, HRV, heart rate recovery
  - AD8232 placed on the muscle (EMG): muscle activation and fatigue
"""
import numpy as np
from scipy.signal import butter, filtfilt, find_peaks

from sensors import FS

# Optical pulse: keep only 0.5-5 Hz (30-300 BPM), the rest is noise or drift
_B_PULSE, _A_PULSE = butter(2, [0.5, 5], btype="band", fs=FS)
# EMG: the AD8232 passes signal up to ~40 Hz. We cut below 15 Hz to get rid of
# electrode movement (slow artefacts) and keep the muscle activity.
_B_EMG_HP, _A_EMG_HP = butter(3, 15, btype="high", fs=FS)
# envelope: after rectification, smooth below 3 Hz
_B_ENV, _A_ENV = butter(2, 3, btype="low", fs=FS)


def _fill_gaps(x, max_missing=0.2):
    """Fills the gaps (electrode detached). If too much is missing, give up."""
    x = np.asarray(x, dtype=float)
    bad = np.isnan(x)
    if len(x) == 0 or bad.mean() > max_missing:
        return None
    if bad.any():
        idx = np.arange(len(x))
        x[bad] = np.interp(idx[bad], idx[~bad], x[~bad])
    return x


# ---------------------------------------------------------------- PULSE
def clean_pulse(x):
    x = np.asarray(x, dtype=float)
    if len(x) < FS * 3:
        return None
    return filtfilt(_B_PULSE, _A_PULSE, x - np.mean(x))


def pulse_metrics(raw):
    """Heart rate (BPM), HRV (RMSSD in ms) and how irregular the rhythm is."""
    sig = clean_pulse(raw)
    if sig is None or np.std(sig) < 3:          # flat signal: the sensor is not touching the skin
        return None
    span = np.percentile(sig, 98) - np.percentile(sig, 2)
    peaks, _ = find_peaks(sig, distance=int(0.33 * FS), prominence=0.4 * span)
    ibi = np.diff(peaks) / FS                   # the time between beats, in seconds
    ibi = ibi[(ibi > 0.33) & (ibi < 2.0)]
    if len(ibi) < 3:
        return None
    med = np.median(ibi)
    ok = ibi[np.abs(ibi - med) < 0.3 * med]     # remove wrongly detected beats
    if len(ok) < 3:
        ok = ibi
    return {
        "bpm": float(60 / np.median(ok)),
        "rmssd": float(np.sqrt(np.mean(np.diff(ok) ** 2)) * 1000),
        "rr_cv": float(np.std(ok) / np.mean(ok)),
        "rr_ms": [float(v * 1000) for v in ok],
        "n_beats": int(len(peaks)),
        "signal": sig,
        "peaks": peaks,
    }


def live_bpm(raw):
    m = pulse_metrics(raw)
    return None if m is None else m["bpm"]


def heart_rate_recovery(recovery_raw):
    """
    The heart rate right after exercise (the first 8 s of rest, when the sensor is still)
    minus the heart rate after ~30 s. The more it drops, the better the fitness.
    """
    if len(recovery_raw) < FS * 16:
        return None, None, None
    start = pulse_metrics(recovery_raw[:8 * FS])
    end = pulse_metrics(recovery_raw[-8 * FS:])
    if start is None or end is None:
        return None, None, None
    return start["bpm"] - end["bpm"], start["bpm"], end["bpm"]


# ---------------------------------------------------------------- EMG (AD8232 on the muscle)
def emg_envelope(raw):
    """High-pass filter -> rectification -> smoothing = how hard the muscle is working."""
    x = _fill_gaps(raw)
    if x is None or len(x) < FS * 2:
        return None
    x = filtfilt(_B_EMG_HP, _A_EMG_HP, x)
    return filtfilt(_B_ENV, _A_ENV, np.abs(x))


def emg_live_level(raw):
    """The activation level over the last half second (for the on-screen bar)."""
    x = np.asarray(raw, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < FS:
        return 0.0
    x = filtfilt(_B_EMG_HP, _A_EMG_HP, x)
    return float(np.mean(np.abs(x[-FS // 2:])))


def emg_metrics(effort_raw, rest_raw):
    """
    Muscle activation on each repetition (push-up) and the fatigue index.
    Index = activation on the last repetitions / activation on the first ones.
    For the same effort, a tired muscle needs more activation,
    so an index well above 1 means fatigue.
    """
    env = emg_envelope(effort_raw)
    if env is None:
        return {"ok": False}
    rest_env = emg_envelope(rest_raw)
    baseline = float(np.median(rest_env)) if rest_env is not None else float(np.percentile(env, 5))
    env = env - baseline
    span = np.percentile(env, 99) - np.percentile(env, 5)
    if span < 5:  # almost no activation: the electrodes are probably not placed well
        return {"ok": False}
    peaks, _ = find_peaks(env, distance=int(0.8 * FS), prominence=0.35 * span)
    if len(peaks) < 3:
        return {"ok": False, "reps_emg": int(len(peaks))}
    heights = env[peaks]
    third = max(1, len(heights) // 3)
    return {
        "ok": True,
        "reps_emg": int(len(peaks)),
        "activation": float(np.mean(heights)),
        # how strong the contraction is compared with rest
        "activation_vs_rest": float(np.mean(heights) / max(baseline, 1e-6)),
        "fatigue_index": float(np.mean(heights[-third:]) / max(np.mean(heights[:third]), 1e-6)),
        "envelope": env,
    }
