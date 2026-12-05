<p align="center">
  <img src="docs/banner.svg" alt="CoraOne by Fizaktiv" width="100%">
</p>

<p align="center">
  <b>Stația care îți spune dacă ești gata de antrenament.</b><br>
  Puls, HRV, activare musculară, scanare corporală și tehnica mișcării, într-o singură evaluare.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3dd9b3?logo=python&logoColor=white">
  <img alt="ESP32" src="https://img.shields.io/badge/ESP32-Arduino-3dd9b3?logo=espressif&logoColor=white">
  <img alt="Qt" src="https://img.shields.io/badge/UI-PySide6-3dd9b3?logo=qt&logoColor=white">
  <img alt="MediaPipe" src="https://img.shields.io/badge/Vision-MediaPipe-3dd9b3">
  <img alt="Fizaktiv" src="https://img.shields.io/badge/by-FIZAKTIV-ef5b7a">
</p>

---

## Ce este CoraOne

**CoraOne** este stația de evaluare sportivă dezvoltată de **Fizaktiv**. Sportivul își apropie cardul, iar stația îi măsoară starea înainte, în timpul și după efort. La final primește un raport cu recomandări adaptate sportului său.

| | |
|---|---|
| 🪪 **Identificare RFID** | Fiecare sportiv are un card. Profilul și istoricul evaluărilor se încarcă automat. |
| ❤️ **Puls și HRV** | Pulsul în repaus, intervalele R-R, variabilitatea ritmului cardiac și recuperarea după efort. |
| 💪 **Activare musculară** | Senzorul AD8232 pus pe mușchi măsoară cât de tare lucrează mușchiul și oboseala lui. |
| 📷 **Viziune computerizată** | Scanare corporală la 360°, numărarea flotărilor și analiza tehnicii și a tempoului (MediaPipe Pose). |
| 📊 **Rezultate pe sport** | Scoruri pe zone, evoluția față de evaluarea anterioară, estimarea body fat și recomandări calorice. |
| 🤖 **Antrenor AI** | Explică rezultatele pe înțelesul sportivului (Claude). Fără internet, folosește texte construite din reguli. |
| 📱 **Aplicație de telefon** | Datele live și rapoartele se văd de pe telefon, prin codul QR afișat pe stație. |
| 📄 **Raport PDF** | Toate rezultatele pe o pagină A4, gata de printat sau de trimis. |

## Cum funcționează o evaluare

```
 Card RFID ─► Profil ─► Scanare 360° ─► ÎNAINTE: puls, HRV ─► ÎN TIMPUL: 5 flotări ─► DUPĂ: recuperare ─► Raport
```

1. Sportivul își apropie cardul de cititorul RC522. Se încarcă profilul sau se creează unul nou.
2. Completează datele: sex, vârstă, înălțime, greutate, circumferințe, antrenamente pe săptămână.
3. Se rotește 360° în fața camerei pentru scanarea corporală.
4. **Înainte de efort:** puls în repaus, intervale R-R, HRV.
5. **În timpul efortului:** 5 flotări. Camera urmărește tehnica și tempoul, iar AD8232 urmărește mușchiul.
6. **După efort:** cât de repede revine pulsul.
7. **Rezultate:** tab-urile Sport, Evoluție, Nutriție și Tempo, plus raportul PDF.

## Hardware

<p align="center">
  <a href="docs/schema_circuit_CoraOne.svg"><img src="docs/schema_circuit_CoraOne.svg" alt="Schema electrică CoraOne" width="100%"></a>
  <br><sub>Schema de conexiuni, schema bloc și amplasarea în carcasă (CO-HW-001, format A3). Click pe imagine pentru varianta mare.</sub>
</p>

| Componentă | Rol | Conexiune la ESP32 |
|---|---|---|
| **ESP32 DevKit V1** | Citește senzorii la 500 Hz și trimite datele pe USB | — |
| **Senzor de puls (PPG)** | BPM și intervale R-R | `S → VP (GPIO36)`, `+ → 3V3`, `- → GND` |
| **AD8232** | Contracția musculară (EMG) | `OUTPUT → D35`, `LO+ → D32`, `LO- → D33`, `3.3V → 3V3` |
| **RC522 (RFID)** | Cardurile sportivilor | `SDA → D5`, `SCK → D18`, `MOSI → D23`, `MISO → D19`, `RST → D4`, `3.3V → 3V3` |
| **Cameră web** | Scanare corporală și analiza mișcării | USB la laptop |

> ⚠️ RC522 se alimentează **doar la 3.3V**, niciodată la 5V.

### Firmware-ul (Arduino)

Codul pentru ESP32 este în [`esp32_firmware/esp32_firmware.ino`](esp32_firmware/esp32_firmware.ino).

1. În Arduino IDE instalează placa **esp32 by Espressif** și biblioteca **MFRC522** (miguelbalboa).
2. Alege **Tools → Board → ESP32 Dev Module**, cu Serial Monitor la **115200**.
3. Încarcă programul pe placă.

Setarea `MOD_PLOTTER` din cod alege modul de lucru: `false` pentru aplicația CoraOne, `true` pentru grafice live în Serial Plotter.

Comenzi în Serial Monitor: `C` calibrează EMG, `L` listează cardurile, `X` șterge cardurile, `Q` mod silențios.

Fișierul `.ino` conține și ghidul complet de folosire a senzorilor: așezarea electrozilor, presiunea senzorului de puls și reducerea zgomotului.

## Instalare și rulare

```bash
pip install -r requirements.txt
```

```bash
python app.py --port COM3            # cu stația CoraOne conectată (ESP32 + senzori)
python app.py --demo                 # senzori simulați, cu camera
python app.py --demo --no-camera     # fără senzori și fără cameră
```

Opțiuni: `--quick` (pași mai scurți), `--camera 1` (altă cameră).

Pentru antrenorul AI, setează variabila de mediu `ANTHROPIC_API_KEY`. Fără ea, aplicația merge normal și generează explicațiile din reguli.

### Aplicația de telefon

Cât timp rulează stația, telefonul din aceeași rețea WiFi poate deschide aplicația web scanând codul QR de pe ecranul de start. Accesul e protejat cu un cod nou la fiecare pornire.

## Structura proiectului

```
├── app.py                 aplicația desktop (fluxul evaluării și interfața)
├── sensors.py             datele de la ESP32 sau simulatorul pentru demo
├── signal_proc.py         puls, HRV, recuperare, activarea și oboseala mușchiului
├── vision.py              camera: MediaPipe Pose, scanarea 360°, numărarea repetărilor
├── tempo.py               tempoul flotărilor și sugestii
├── body_fat.py            estimarea grăsimii corporale (US Navy + Deurenberg)
├── nutrition.py           recomandarea calorică: menținere, deficit sau surplus
├── sports.py              profilurile sporturilor și scorurile pe zone
├── progress.py            evoluția față de evaluarea anterioară
├── ai_coach.py            antrenorul AI
├── report_pdf.py          raportul PDF
├── profiles.py            profilurile sportivilor, legate de cardul RFID
├── server.py              serverul pentru aplicația de telefon
├── web/                   aplicația de telefon (PWA)
├── models/                modelul MediaPipe Pose
└── esp32_firmware/        firmware-ul ESP32 (Arduino)
```

## Plan de afaceri

CoraOne se vinde ca **kit de senzori** (ESP32, AD8232, senzor de puls, RFID, în carcasă proprie), fabricat în loturi de 500 de bucăți, împreună cu **aplicația CoraOne** pe abonament. Aplicația rulează pe laptopul sau telefonul clientului și folosește camera acestuia. FIZAKTIV se ocupă în România de testare, vânzare, suport și mentenanța aplicației.

| | |
|---|---|
| **Preț kit** | 1.850 lei + TVA |
| **Abonament aplicație** | 25 lei / lună sau 170 lei / an |
| **Cost direct pe kit** | 161 lei |
| **Investiție inițială** | 80.710 lei |
| **Necesar total de finanțare** | 213.448 lei |
| **Profit net estimat** | -35.302 lei (anul 1) · 275.327 lei (anul 2) · 948.657 lei (anul 3) |

📄 Planul complet de producție și costuri: [PDF](docs/Plan_afaceri_CoraOne.pdf) · [Word](docs/Plan_afaceri_CoraOne.docx)

Toate valorile sunt estimări și trebuie confirmate prin oferte reale.

## Notă

CoraOne este un prototip. Pragurile și estimările (body fat, calorii, scoruri) sunt orientative și nu înlocuiesc un medic, un nutriționist sau un antrenor. Pentru sportivii sub 18 ani, aplicația nu propune deficit caloric.

Datele sportivilor (`data/`) rămân doar pe stație și nu sunt incluse în acest repository.

## Echipa

Realizat de echipa **Pescarii** la **PoliHack v.20**:

- **Florea David** — software
- **Dan David** — hardware
- **Covrig Alessio** — design
- **Kiss Cezar** — documentație

---

<p align="center">
  <b>CoraOne</b> · © 2026 <b>FIZAKTIV</b>. Toate drepturile rezervate.
</p>
