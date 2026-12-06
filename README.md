<p align="center">
  <img src="docs/banner.svg" alt="CoraOne by Pescarii" width="100%">
</p>

<p align="center">
  <b>The station that tells you whether you are ready to train.</b><br>
  Heart rate, HRV, muscle activation, body scan and movement technique, in a single assessment.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3dd9b3?logo=python&logoColor=white">
  <img alt="ESP32" src="https://img.shields.io/badge/ESP32-Arduino-3dd9b3?logo=espressif&logoColor=white">
  <img alt="Qt" src="https://img.shields.io/badge/UI-PySide6-3dd9b3?logo=qt&logoColor=white">
  <img alt="MediaPipe" src="https://img.shields.io/badge/Vision-MediaPipe-3dd9b3">
  <img alt="Pescarii" src="https://img.shields.io/badge/by-PESCARII-ef5b7a">
</p>

---

## What is CoraOne

**CoraOne** is the sports assessment station developed by **Pescarii**. The athlete taps their card, and the station measures their condition before, during and after exercise. At the end they get a report with recommendations tailored to their sport.

| | |
|---|---|
| 🪪 **RFID identification** | Every athlete has a card. Their profile and assessment history load automatically. |
| ❤️ **Heart rate and HRV** | Resting heart rate, R-R intervals, heart rate variability and recovery after exercise. |
| 💪 **Muscle activation** | The AD8232 sensor placed on the muscle measures how hard the muscle works and how it tires. |
| 📷 **Computer vision** | 360° body scan, push-up counting and technique and tempo analysis (MediaPipe Pose). |
| 📊 **Sport-specific results** | Scores by area, progress since the previous assessment, body fat estimate and calorie recommendations. |
| 🤖 **AI coach** | Explains the results in plain language (Claude). Without internet, it uses rule-based texts. |
| 📱 **Phone app** | Live data and reports can be viewed on a phone, through the QR code shown on the station. |
| 📄 **PDF report** | All results on one A4 page, ready to print or send. |

## How an assessment works

```
 RFID card ─► Profile ─► 360° scan ─► BEFORE: heart rate, HRV ─► DURING: 5 push-ups ─► AFTER: recovery ─► Report
```

1. The athlete holds their card to the RC522 reader. Their profile loads, or a new one is created.
2. They fill in their data: sex, age, height, weight, circumferences, training sessions per week.
3. They turn 360° in front of the camera for the body scan.
4. **Before exercise:** resting heart rate, R-R intervals, HRV.
5. **During exercise:** 5 push-ups. The camera tracks technique and tempo, and the AD8232 tracks the muscle.
6. **After exercise:** how quickly the heart rate comes down.
7. **Results:** the Sport, Progress, Nutrition and Tempo tabs, plus the PDF report.

## Hardware

<p align="center">
  <a href="docs/circuit_diagram_CoraOne.svg"><img src="docs/circuit_diagram_CoraOne.svg" alt="CoraOne circuit diagram" width="100%"></a>
  <br><sub>Wiring diagram, block diagram and enclosure layout (CO-HW-001, A3 format). Click the image for the full-size version.</sub>
</p>

| Component | Role | Connection to the ESP32 |
|---|---|---|
| **ESP32 DevKit V1** | Reads the sensors at 500 Hz and sends the data over USB | — |
| **Pulse sensor (PPG)** | BPM and R-R intervals | `S → VP (GPIO36)`, `+ → 3V3`, `- → GND` |
| **AD8232** | Muscle contraction (EMG) | `OUTPUT → D35`, `LO+ → D32`, `LO- → D33`, `3.3V → 3V3` |
| **RC522 (RFID)** | The athletes' cards | `SDA → D5`, `SCK → D18`, `MOSI → D23`, `MISO → D19`, `RST → D4`, `3.3V → 3V3` |
| **Webcam** | Body scan and movement analysis | USB to the laptop |

> ⚠️ The RC522 must be powered **at 3.3V only**, never at 5V.

### The firmware (Arduino)

The ESP32 code is in [`esp32_firmware/esp32_firmware.ino`](esp32_firmware/esp32_firmware.ino).

1. In the Arduino IDE, install the **esp32 by Espressif** board package and the **MFRC522** library (miguelbalboa).
2. Select **Tools → Board → ESP32 Dev Module**, with the Serial Monitor at **115200**.
3. Upload the program to the board.

The `PLOTTER_MODE` setting in the code chooses the operating mode: `false` for the CoraOne app, `true` for live charts in the Serial Plotter.

Serial Monitor commands: `C` calibrates the EMG, `L` lists the cards, `X` deletes the cards, `Q` quiet mode.

The `.ino` file also contains the full guide to using the sensors: electrode placement, pulse sensor pressure and noise reduction.

## Installation and running

```bash
pip install -r requirements.txt
```

```bash
python app.py --port COM3            # with the CoraOne station connected (ESP32 + sensors)
python app.py --demo                 # simulated sensors, with the camera
python app.py --demo --no-camera     # no sensors and no camera
```

Options: `--quick` (shorter steps), `--camera 1` (another camera).

For the AI coach, set the `ANTHROPIC_API_KEY` environment variable. Without it, the app works normally and builds the explanations from rules.

### The phone app

While the station is running, a phone on the same WiFi network can open the web app by scanning the QR code on the start screen. Access is protected by a new code every time the program starts.

## Project structure

```
├── app.py                 the desktop app (assessment flow and interface)
├── sensors.py             data from the ESP32, or the simulator for the demo
├── signal_proc.py         heart rate, HRV, recovery, muscle activation and fatigue
├── vision.py              camera: MediaPipe Pose, 360° scan, repetition counting
├── tempo.py               push-up tempo and suggestions
├── body_fat.py            body fat estimate (US Navy + Deurenberg)
├── nutrition.py           calorie recommendation: maintenance, deficit or surplus
├── sports.py              sport profiles and scores by area
├── progress.py            progress since the previous assessment
├── ai_coach.py            the AI coach
├── report_pdf.py          the PDF report
├── profiles.py            athlete profiles, linked to the RFID card
├── server.py              the server for the phone app
├── web/                   the phone app (PWA)
├── models/                the MediaPipe Pose model
└── esp32_firmware/        the ESP32 firmware (Arduino)
```

The data keys saved on the station (for example `nume`, `flotari`, `puls_repaus`) are kept in Romanian, so that data recorded by earlier versions keeps working.

## Business plan

CoraOne is sold as a **sensor kit** (ESP32, AD8232, pulse sensor, RFID, in a custom enclosure), manufactured in batches of 500 units, together with the **CoraOne app** on a subscription. The app runs on the customer's laptop or phone and uses its camera. PESCARII handles testing, sales, support and app maintenance in Romania.

| | |
|---|---|
| **Kit price** | 1,850 RON + VAT |
| **App subscription** | 25 RON / month or 170 RON / year |
| **Direct cost per kit** | 161 RON |
| **Initial investment** | 80,710 RON |
| **Total funding required** | 213,448 RON |
| **Estimated net profit** | −35,302 RON (year 1) · 275,327 RON (year 2) · 948,657 RON (year 3) |

📄 The full production and cost plan: [PDF](docs/Business_plan_CoraOne.pdf) · [Word](docs/Business_plan_CoraOne.docx)

All figures are estimates and must be confirmed with real quotes.

## Note

CoraOne is a prototype. The thresholds and estimates (body fat, calories, scores) are indicative and do not replace a doctor, a nutritionist or a coach. For athletes under 18, the app does not suggest a calorie deficit.

The athletes' data (`data/`) stays on the station only and is not included in this repository.

## Team

Built by team **Pescarii** at **PoliHack v.20**:

- **Florea David** — software
- **Dan David** — hardware
- **Covrig Alessio** — design
- **Kiss Cezar** — documentation

---

<p align="center">
  <b>CoraOne</b> · © 2026 <b>PESCARII</b>. All rights reserved.
</p>
