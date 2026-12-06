"""
Receiving the data from the ESP32 (or simulating it in demo mode).

The ESP32 sends lines over USB in this form:
    E,<pulse>,<emg>  at 250 Hz
        pulse = the PPG sensor (finger/ear), 0..4095
        emg   = AD8232 placed on the muscle, 0..4095 (-1 = electrode detached)
    R,<uid>          an RFID card was held to the reader
    I,<message>      information
"""
import queue
import threading
import time

import numpy as np

FS = 250  # samples per second


class SensorHub:
    """Holds all received data and the RFID events."""

    def __init__(self):
        self.lock = threading.Lock()
        self.pulse = []
        self.emg = []
        self.lead_off = False
        self.cards = queue.Queue()     # UIDs read by the RC522
        self.raw_lines = 0             # how many lines arrived on serial (any format)
        self.last_raw = ""
        self.info = []
        self.error = None
        self.running = True
        # used only by the simulator, so the data follows the test
        self.sim_effort = 0.0
        self.sim_muscle = 0.0

    # ---------- used by the application ----------
    def index(self):
        with self.lock:
            return len(self.pulse)

    def segment(self, start, end=None):
        with self.lock:
            end = len(self.pulse) if end is None else end
            return (np.array(self.pulse[start:end], dtype=float),
                    np.array(self.emg[start:end], dtype=float))

    def recent(self, seconds):
        with self.lock:
            n = int(seconds * FS)
            return (np.array(self.pulse[-n:], dtype=float),
                    np.array(self.emg[-n:], dtype=float))

    def next_card(self):
        try:
            return self.cards.get_nowait()
        except queue.Empty:
            return None

    def stop(self):
        self.running = False

    # ---------- internal ----------
    def _add_sample(self, pulse, emg):
        with self.lock:
            self.lead_off = emg < 0
            self.pulse.append(pulse)
            self.emg.append(np.nan if emg < 0 else emg)
            # keep at most 15 minutes in memory
            if len(self.pulse) > FS * 900:
                del self.pulse[:FS * 60]
                del self.emg[:FS * 60]


# ============================================================================
#  Reading from the serial port
# ============================================================================
def start_serial(hub, port, baud=115200):
    def run():
        try:
            import serial
            ser = serial.Serial()
            ser.port, ser.baudrate, ser.timeout = port, baud, 1
            # IMPORTANT for the ESP32: DTR and RTS are wired to the EN and BOOT pins.
            # If they stay active when the port opens, the board stays stuck in reset
            # and sends nothing. We turn them off before opening.
            ser.dtr = False
            ser.rts = False
            ser.open()
            with ser:
                print(f"[SERIAL] Port {port} open at {baud} baud. Waiting for data from the ESP32...")
                time.sleep(0.5)
                ser.reset_input_buffer()
                shown = 0
                while hub.running:
                    raw = ser.readline().decode(errors="ignore").strip()
                    if not raw:
                        continue
                    hub.raw_lines += 1
                    hub.last_raw = raw
                    if shown < 3:                # the first lines, so you can see what the board sends
                        print("[SERIAL] received:", raw)
                        shown += 1
                    parts = raw.split(",")
                    try:
                        if parts[0] == "E" and len(parts) == 3:
                            hub._add_sample(int(parts[1]), int(parts[2]))
                        elif parts[0] == "R" and len(parts) == 2:
                            uid = parts[1].strip().upper()
                            print("[CARD] received from the ESP32:", uid)
                            hub.cards.put(uid)
                        elif parts[0] == "I":
                            hub.info.append(",".join(parts[1:]))
                            print("[ESP32]", hub.info[-1])
                    except ValueError:
                        continue
        except Exception as e:           # wrong port, cable unplugged etc.
            hub.error = str(e)

    threading.Thread(target=run, daemon=True).start()


# ============================================================================
#  Simulator (demo mode, no sensors)
# ============================================================================
def start_simulator(hub):
    """Realistic pulse and EMG that react to effort and movement."""

    def run():
        rng = np.random.default_rng()
        t, beat, hr, fatigue = 0.0, 0.5, 68.0, 1.0
        while hub.running:
            for _ in range(10):
                target = 68 + 70 * hub.sim_effort
                tau = 6.0 if target > hr else 20.0
                hr += (target - hr) / (tau * FS)
                rr = 60.0 / hr
                if t > beat + rr:
                    beat += rr + rng.normal(0, 0.035 * (1 - 0.6 * hub.sim_effort))
                d = t - beat
                pulse = (2000 + 700 * np.exp(-((d - 0.12) / 0.06) ** 2)
                         + 200 * np.exp(-((d - 0.35) / 0.07) ** 2)
                         + 60 * np.sin(2 * np.pi * 0.25 * t)
                         + rng.normal(0, 12 + 40 * hub.sim_effort))
                if hub.sim_effort > 0.3:
                    fatigue += 0.4 / (30 * FS)
                amp = 15 + 420 * hub.sim_muscle * fatigue
                emg = 2048 + rng.normal(0, amp) + 40 * np.sin(2 * np.pi * 0.45 * t)
                hub._add_sample(int(np.clip(pulse, 0, 4095)), int(np.clip(emg, 0, 4095)))
                t += 1 / FS
            time.sleep(10 / FS)

    threading.Thread(target=run, daemon=True).start()
