//============================================================================
//CREDITS

//MADE BY PESCARII AT POLIHACK V.20
//SOFTWARE MADE BY FLOREA DAVID
//HARDWARE MADE BY DAN DAVID
//DESIGNED BY COVRIG ALESSIO
//DOCUMENTED BY KISS CEZAR

//=============================================================================

// ============================================================================
//  CORAONE by FIZAKTIV - ESP32 DevKit V1 firmware  (version 2, optimised)
//
//  Sensors:
//    - AD8232 placed on a muscle -> muscle contraction (EMG), level 0..1023
//    - PPG pulse sensor          -> BPM and R-R intervals (IBI), on a finger or ear
//    - RC522 (RFID)              -> the athletes' cards, stored permanently
//
//  Libraries (Arduino IDE -> Library Manager):
//    - "MFRC522" (GithubCommunity / miguelbalboa)
//    - Preferences and WiFi already come with the ESP32 board package (esp32 by Espressif)
//
//  Board: Tools -> Board -> "ESP32 Dev Module", Serial Monitor at 115200.
// ============================================================================
//
//  CONNECTIONS
//  -----------
//    Pulse sensor  S / SIGNAL -> VP    |  +  -> 3V3   |  -  -> GND
//    AD8232        OUTPUT     -> D35   | LO+ -> D32   | LO- -> D33
//                  3.3V       -> 3V3   | GND -> GND   | SDN not connected
//    RC522         SDA(SS)    -> D5    | SCK -> D18   | MOSI -> D23 | MISO -> D19
//                  RST        -> D4    | 3.3V -> 3V3 (NEVER 5V) | GND -> GND
//
// ============================================================================
//  HOW TO GET THE BEST OUT OF THE SENSORS (for our use case)
// ============================================================================
//
//  1) AD8232 FOR MUSCLE CONTRACTION
//  --------------------------------
//  - The AD8232 is made for ECG: the standard module only passes ~0.5-40 Hz,
//    while the muscle signal (EMG) is mainly between ~20 and 500 Hz. So we do NOT
//    see the "raw" EMG signal, only its lower part. That is why the program
//    does NOT try to analyse the shape of the signal, but computes the
//    ENVELOPE (how hard the muscle is working): high-pass filter -> absolute
//    value -> smoothing. This is the right method for this module.
//  - For quality EMG, the right choice in the future is a dedicated sensor
//    (e.g. MyoWare) or changing the filters on the module (SMD soldering).
//  - Electrodes: NEW, with gel (Ag/AgCl), for every athlete. Skin cleaned with
//    a wet wipe / alcohol and dried. Old electrodes = lots of noise.
//  - Placement: RED and YELLOW on the "belly" of the muscle (its thickest part),
//    2-3 cm apart, ALONG the fibres. GREEN (reference) on a bone,
//    away from the muscle (knee for the thigh, elbow for the arm).
//    * push-ups -> triceps (back of the arm) or pectoral
//    One AD8232 = one muscle; choose the muscle of the exercise.
//  - Wires: taped to the skin, so they do not pull on the electrodes when moving.
//    Moving wires cause the largest artefacts.
//  - 50 Hz mains noise: laptop ON BATTERY (also for safety!),
//    away from extension leads and chargers.
//  - Calibration: command 'C' in the Serial Monitor -> 3 s relaxed, 3 s tensed to
//    the maximum. Without calibration, the level adapts by itself over time.
//
//  2) THE PULSE SENSOR (PPG) FOR BPM AND R-R
//  -----------------------------------------
//  - PRESSURE is the most important thing: pressed too hard = the blood is pushed
//    out of the finger and the signal disappears; too lightly = noise from movement and light.
//    Use the velcro strap or the ear clip, do NOT hold it by hand.
//  - The EARLOBE is more stable than the finger when the athlete moves.
//  - Keep the sensor away from strong light (sun, lamp): cover it.
//  - Cold hands give a weak signal: warm your hands first.
//  - Transparent film (the sticker in the kit) on the sensor face: it protects it
//    from sweat.
//  - The R-R intervals (IBI) are measured CORRECTLY ONLY AT REST, keeping still. During
//    push-ups the optical signal is ruined by movement: measure the pulse
//    before and right after the exercise, not during it.
//  - Powered at 3.3V, so the signal stays within the ESP32 ADC range.
//
//  3) ESP32 (ADC) - OPTIMISATIONS ALREADY IN THE CODE
//  --------------------------------------------------
//  - ADC1 pins only (D32-D39): ADC2 does not work with WiFi on.
//  - WiFi and Bluetooth OFF: the radio adds noise to the analog readings.
//  - Precise sampling at 500 Hz with an average of 4 readings (oversampling) ->
//    less noise. 250 values/s are sent to the PC (the average of 2 samples).
//  - The RFID runs on the ESP32's other core (core 0), so that reading the
//    card does not disturb the sensor sampling rhythm (core 1).
//  - Pin D34 turned out to be faulty on the test board, so the pulse sensor
//    was moved to VP (GPIO36).
//  - Recommended HARDWARE: a 100 nF (0.1 uF) capacitor between VP (GPIO36) and GND
//    and one between D35 and GND, as close to the board as possible (they reduce ADC noise).
//
// ============================================================================
//  SERIAL PROTOCOL (when PLOTTER_MODE = false) - compatible with the Python app
//  When PLOTTER_MODE = true only this is sent:  Pulse:<wave>,Contraction:<0..1023>,BPM:<bpm>
// ============================================================================
//    E,<pulse>,<emg>     250/s  raw signal (emg = -1 when the electrode is detached)
//    M,<0..1023>         50/s   the muscle contraction level
//    B,<bpm>,<ibi_ms>    on every detected heartbeat (IBI = R-R interval)
//    R,<uid>             RFID card registered (hex code, e.g. R,A1B2C3D4)
//    I,<message>         information (new card, memory full, calibration etc.)
//
//  COMMANDS (typed in the Serial Monitor, then Enter):
//    C  = calibrate the EMG (3 s relaxed, 3 s tensed)
//    L  = list the stored cards
//    X  = delete all stored cards
//    Q  = "quiet" mode: stops the E lines (good for reading in the Serial Monitor)
// ============================================================================

#include <SPI.h>
#include <MFRC522.h>
#include <Preferences.h>
#include <WiFi.h>
#include <stdarg.h>

// ============================================================================
//  DISPLAY MODE  <-- change it here
//    true  = SERIAL PLOTTER (Tools -> Serial Plotter, 115200): live charts of
//            Pulse (wave), Contraction (0..1023) and BPM. No text.
//    false = THE PYTHON APP: the E / M / B / R / I protocol above.
// ============================================================================
#define PLOTTER_MODE false

// ---------------------------------------------------------------- pins
const int PULSE_PIN = 36;
const int EMG_PIN   = 35;
const int LO_PLUS   = 32;
const int LO_MINUS  = 33;
const int RFID_SS   = 5;
const int RFID_RST  = 4;

// ---------------------------------------------------------------- RFID
const int MAX_CARDS = 20;                // the maximum number of stored cards
MFRC522 rfid(RFID_SS, RFID_RST);
Preferences prefs;                       // permanent memory (kept without power)
String cards[MAX_CARDS];
int nCards = 0;
SemaphoreHandle_t cardsMutex;

// ---------------------------------------------------------------- sampling
const unsigned long SAMPLE_US = 2000;    // 500 Hz
const int OVERSAMPLE = 4;                // 4 ADC readings averaged per sample
unsigned long nextSample;
bool quietMode = false;

// ---------------------------------------------------------------- EMG
float emgBase = 0, emgEnv = 0;
const float EMG_A_BASE = 0.10f;          // high-pass ~8 Hz (removes drift and slow movement)
const float EMG_A_ENV  = 0.02f;          // envelope smoothing ~1.6 Hz
float emgRest = 1e9, emgMax = 0;
const float EMG_MIN_SPAN = 8.0f;         // minimum rest-max difference (avoids amplified noise)
int emgLevel = 0;
unsigned long nextEmgPrint = 0;
// calibration (without blocking the sampling)
enum CalState { CAL_NONE, CAL_SETTLE, CAL_REST, CAL_WAIT, CAL_MAX };
CalState calState = CAL_NONE;
unsigned long calEnd = 0;
double calSum = 0; long calN = 0; float calPeak = 0;

// ---------------------------------------------------------------- pulse
float pulseBase = 0, pulseLp = 0, pulseAmp = 0;
const float PULSE_A_BASE = 0.005f;       // high-pass ~0.4 Hz
const float PULSE_A_LP   = 0.10f;        // low-pass ~8 Hz
const float PULSE_MIN_AMP = 15.0f;       // below this: no finger/ear on the sensor
bool pulseAbove = false;
unsigned long lastBeatMs = 0;
const int IBI_N = 8;
unsigned long ibis[IBI_N];
int ibiCount = 0, ibiPos = 0;
unsigned long nextNoFingerMsg = 0;
int lastBpm = 0;

// ---------------------------------------------------------------- for E (250/s)
long accPulse = 0, accEmg = 0;
int accN = 0;
bool accLeadOff = false;

// Text messages: only in app mode (in the Serial Plotter they would break the chart)
void info(const char *fmt, ...) {
  if (PLOTTER_MODE) return;
  char buf[200];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  Serial.print("I,");
  Serial.println(buf);
}

// ============================================================================
//  ADC with oversampling
// ============================================================================
int readAvg(int pin) {
  long s = 0;
  for (int i = 0; i < OVERSAMPLE; i++) s += analogRead(pin);
  return s / OVERSAMPLE;
}

// ============================================================================
//  RFID: permanent memory
// ============================================================================
void loadCards() {
  prefs.begin("rfid", true);
  nCards = min((int)prefs.getInt("n", 0), MAX_CARDS);   // (int): getInt returns int32_t
  for (int i = 0; i < nCards; i++) {
    cards[i] = prefs.getString(("c" + String(i)).c_str(), "");
  }
  prefs.end();
}

int findCard(const String &uid) {
  for (int i = 0; i < nCards; i++) if (cards[i] == uid) return i;
  return -1;
}

int registerCard(const String &uid) {          // returns the index, or -1 if full
  if (nCards >= MAX_CARDS) return -1;
  cards[nCards] = uid;
  prefs.begin("rfid", false);
  prefs.putString(("c" + String(nCards)).c_str(), uid);
  prefs.putInt("n", nCards + 1);
  prefs.end();
  return nCards++;
}

void clearCards() {
  prefs.begin("rfid", false);
  prefs.clear();
  prefs.end();
  nCards = 0;
}

// Runs on core 0, separate from the sampling.
void rfidTask(void *) {
  String lastUid = "";
  unsigned long lastTime = 0;
  for (;;) {
    if (rfid.PICC_IsNewCardPresent() && rfid.PICC_ReadCardSerial()) {
      String uid = "";
      for (byte i = 0; i < rfid.uid.size; i++) {
        if (rfid.uid.uidByte[i] < 0x10) uid += "0";
        uid += String(rfid.uid.uidByte[i], HEX);
      }
      uid.toUpperCase();
      rfid.PICC_HaltA();
      rfid.PCD_StopCrypto1();

      // same card held on the reader: only once every 3 seconds
      if (uid != lastUid || millis() - lastTime > 3000) {
        lastUid = uid;
        lastTime = millis();
        xSemaphoreTake(cardsMutex, portMAX_DELAY);
        int idx = findCard(uid);
        bool isNew = false;
        if (idx < 0) {
          idx = registerCard(uid);
          isNew = idx >= 0;
        }
        int total = nCards;
        xSemaphoreGive(cardsMutex);

        if (idx < 0) {
          info("Memory full (%d/%d cards) - card %s was NOT registered. "
               "Command X deletes the cards.", MAX_CARDS, MAX_CARDS, uid.c_str());
        } else {
          if (isNew) {
            info("New card registered: %s (#%d, %d/%d)", uid.c_str(), idx + 1, total, MAX_CARDS);
          } else {
            info("Known card: %s (#%d)", uid.c_str(), idx + 1);
          }
          if (!PLOTTER_MODE) Serial.printf("R,%s\n", uid.c_str());
        }
      }
    }
    vTaskDelay(pdMS_TO_TICKS(100));
  }
}

// ============================================================================
//  EMG: envelope + level 0..1023
// ============================================================================
void processEmg(int raw) {
  emgBase += EMG_A_BASE * (raw - emgBase);
  emgEnv  += EMG_A_ENV * (fabsf(raw - emgBase) - emgEnv);

  // step-by-step calibration
  if (calState != CAL_NONE) {
    unsigned long now = millis();
    if (calState == CAL_REST) { calSum += emgEnv; calN++; }
    if (calState == CAL_MAX && emgEnv > calPeak) calPeak = emgEnv;
    if (now >= calEnd) {
      if (calState == CAL_SETTLE) {
        info("Calibration: stay RELAXED for 3 seconds...");
        calState = CAL_REST; calEnd = now + 3000; calSum = 0; calN = 0;
      } else if (calState == CAL_REST) {
        emgRest = calN ? calSum / calN : emgEnv;
        info("Now TENSE the muscle to the MAXIMUM for 3 seconds!");
        calState = CAL_WAIT; calEnd = now + 500;
      } else if (calState == CAL_WAIT) {
        calState = CAL_MAX; calEnd = now + 3000; calPeak = 0;
      } else if (calState == CAL_MAX) {
        emgMax = max(calPeak, emgRest + EMG_MIN_SPAN);
        if (calPeak - emgRest < EMG_MIN_SPAN) {
          info("Warning: small relaxed/tensed difference - check the electrodes.");
        }
        info("Calibration done. Rest=%.1f Max=%.1f", emgRest, emgMax);
        calState = CAL_NONE;
      }
    }
  }

  // without calibration: rest follows the minimum, the maximum decays very slowly
  if (calState == CAL_NONE) {
    if (emgEnv < emgRest) emgRest = emgEnv;
    else emgRest += (emgEnv - emgRest) * 0.00005f;   // rises slowly if the baseline signal goes up
    emgMax = max(emgMax * 0.99998f, emgEnv);
    if (emgMax < emgRest + EMG_MIN_SPAN) emgMax = emgRest + EMG_MIN_SPAN;
  }
  float x = (emgEnv - emgRest) / (emgMax - emgRest);
  emgLevel = constrain((int)(x * 1023), 0, 1023);
}

// ============================================================================
//  PULSE: beat detection and R-R intervals (IBI)
// ============================================================================
void processPulse(int raw) {
  pulseBase += PULSE_A_BASE * (raw - pulseBase);
  pulseLp   += PULSE_A_LP * ((raw - pulseBase) - pulseLp);
  float x = pulseLp;

  // the signal amplitude, with a slow decay (~2 s)
  pulseAmp = max(pulseAmp * 0.999f, fabsf(x));
  unsigned long now = millis();

  if (pulseAmp < PULSE_MIN_AMP) {
    ibiCount = 0;
    lastBpm = 0;
    if (now >= nextNoFingerMsg) {
      info("Pulse: no finger/ear detected on the sensor");
      nextNoFingerMsg = now + 3000;
    }
    return;
  }

  float thr = 0.5f * pulseAmp;
  bool above = x > thr;
  // beat = upward crossing of the threshold, at least 300 ms after the previous one (max 200 BPM)
  if (above && !pulseAbove && now - lastBeatMs > 300) {
    unsigned long ibi = now - lastBeatMs;
    lastBeatMs = now;
    if (ibi >= 300 && ibi <= 2000) {
      // reject false beats: a deviation of more than 40% from the recent average
      bool ok = true;
      if (ibiCount >= 3) {
        unsigned long sum = 0;
        int n = min(ibiCount, IBI_N);
        for (int i = 0; i < n; i++) sum += ibis[i];
        float avg = (float)sum / n;
        ok = fabsf(ibi - avg) < 0.4f * avg;
      }
      if (ok) {
        ibis[ibiPos] = ibi;
        ibiPos = (ibiPos + 1) % IBI_N;
        ibiCount++;
        unsigned long sum = 0;
        int n = min(ibiCount, IBI_N);
        for (int i = 0; i < n; i++) sum += ibis[i];
        int bpm = (int)(60000.0f * n / sum + 0.5f);
        lastBpm = bpm;
        if (!PLOTTER_MODE) Serial.printf("B,%d,%lu\n", bpm, ibi);
      }
    }
  }
  pulseAbove = above;
}

// ============================================================================
//  Commands from the Serial Monitor
// ============================================================================
void handleCommands() {
  while (Serial.available()) {
    char c = toupper(Serial.read());
    if (c == 'C') {
      calState = CAL_SETTLE; calEnd = millis() + 1000;
      info("Preparing EMG calibration...");
    } else if (c == 'L') {
      xSemaphoreTake(cardsMutex, portMAX_DELAY);
      info("Stored cards: %d/%d", nCards, MAX_CARDS);
      for (int i = 0; i < nCards; i++) info("  #%d  %s", i + 1, cards[i].c_str());
      xSemaphoreGive(cardsMutex);
    } else if (c == 'X') {
      xSemaphoreTake(cardsMutex, portMAX_DELAY);
      clearCards();
      xSemaphoreGive(cardsMutex);
      info("All cards have been deleted.");
    } else if (c == 'Q') {
      quietMode = !quietMode;
      info("Quiet mode %s", quietMode ? "ON (no E lines)" : "OFF");
    }
  }
}

// ============================================================================
void setup() {
  Serial.begin(115200);
  delay(300);

  // radio off = less noise on the ADC
  WiFi.mode(WIFI_OFF);
  btStop();

  pinMode(LO_PLUS, INPUT);
  pinMode(LO_MINUS, INPUT);
  analogReadResolution(12);                       // 0..4095
  analogSetPinAttenuation(PULSE_PIN, ADC_11db);   // range ~0..3.1 V
  analogSetPinAttenuation(EMG_PIN, ADC_11db);
  emgBase = readAvg(EMG_PIN);
  pulseBase = readAvg(PULSE_PIN);

  cardsMutex = xSemaphoreCreateMutex();
  loadCards();
  SPI.begin(18, 19, 23, RFID_SS);                 // SCK, MISO, MOSI, SS
  rfid.PCD_Init();
  byte v = rfid.PCD_ReadRegister(MFRC522::VersionReg);
  if (v == 0x00 || v == 0xFF) info("RC522 not found - check the SPI wires and 3.3V");
  else info("RC522 OK - %d/%d cards stored", nCards, MAX_CARDS);
  xTaskCreatePinnedToCore(rfidTask, "rfid", 4096, NULL, 1, NULL, 0);

  info("CoraOne v2 started. Commands: C=EMG calibration, L=cards, X=delete cards, Q=quiet");
  nextSample = micros();
  nextEmgPrint = millis();
}

void loop() {
  // ------------------------------------------------ sample at 500 Hz
  if ((long)(micros() - nextSample) >= 0) {
    nextSample += SAMPLE_US;
    // if we fell far behind (e.g. after a command), do not catch up in a burst
    if ((long)(micros() - nextSample) > 20000) nextSample = micros() + SAMPLE_US;

    int pulse = readAvg(PULSE_PIN);
    bool leadOff = digitalRead(LO_PLUS) || digitalRead(LO_MINUS);
    int emg = readAvg(EMG_PIN);

    processPulse(pulse);
    if (!leadOff) processEmg(emg);
    else emgLevel = 0;

    // 2 samples -> one E line (250/s), so the Python app receives FS = 250
    accPulse += pulse; accEmg += emg; accN++;
    accLeadOff |= leadOff;
    if (accN == 2) {
      if (!PLOTTER_MODE && !quietMode) {
        Serial.printf("E,%ld,%ld\n", accPulse / 2, accLeadOff ? -1L : accEmg / 2);
      }
      accPulse = accEmg = 0; accN = 0; accLeadOff = false;
    }
  }

  // ------------------------------------------------ 50 lines per second
  if (millis() >= nextEmgPrint) {
    nextEmgPrint += 20;
    if (PLOTTER_MODE) {
      // the pulse wave normalised (+-400), so it shows well next to the others
      int pulsePlot = (pulseAmp >= PULSE_MIN_AMP) ? (int)(pulseLp / pulseAmp * 400) : 0;
      Serial.printf("Pulse:%d,Contraction:%d,BPM:%d\n", pulsePlot, emgLevel, lastBpm);
    } else {
      Serial.printf("M,%d\n", emgLevel);
    }
  }

  handleCommands();
}
