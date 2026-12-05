//============================================================================
//CREDENTIALS

//MADE BY PESCARII AT POLIHACK V.20
//SOFTWARE MADE BY FLOREA DAVID
//HARDWARE MADE BY DAN DAVID
//DESIGNED BY COVRIG ALESSIO
//DOCUMENTED BY KISS CEZAR

//=============================================================================

// ============================================================================
//  OCTAONE by FIZAKTIV - firmware ESP32 DevKit V1  (versiunea 2, optimizata)
//
//  Senzori:
//    - AD8232 pus pe muschi  -> contractia musculara (EMG), nivel 0..1023
//    - senzor de puls PPG    -> BPM si intervale R-R (IBI), pe deget sau ureche
//    - RC522 (RFID)          -> cardurile sportivilor, memorate permanent
//
//  Biblioteci (Arduino IDE -> Library Manager):
//    - "MFRC522" (GithubCommunity / miguelbalboa)
//    - Preferences si WiFi vin deja cu placa ESP32 (esp32 by Espressif)
//
//  Placa: Tools -> Board -> "ESP32 Dev Module", Serial Monitor la 115200.
// ============================================================================
//
//  CONEXIUNI
//  ---------
//    Senzor puls   S / SIGNAL -> vp  |  +  -> 3V3   |  -  -> GND
//    AD8232        OUTPUT     -> D35   | LO+ -> D32   | LO- -> D33
//                  3.3V       -> 3V3   | GND -> GND   | SDN nelegat
//    RC522         SDA(SS)    -> D5    | SCK -> D18   | MOSI -> D23 | MISO -> D19
//                  RST        -> D4    | 3.3V -> 3V3 (NICIODATA la 5V) | GND -> GND
//
// ============================================================================
//  CUM FOLOSESTI OPTIM SENZORII (pentru cazul nostru)
// ============================================================================
//
//  1) AD8232 PENTRU CONTRACTIE MUSCULARA
//  -------------------------------------
//  - AD8232 e facut pentru EKG: modulul obisnuit lasa sa treaca doar ~0.5-40 Hz,
//    iar semnalul muschilor (EMG) e in principal intre ~20 si 500 Hz. Deci NU
//    vedem semnalul EMG "brut", ci doar partea lui de jos. De aceea programul
//    NU incearca sa analizeze forma semnalului, ci calculeaza ANVELOPA
//    (cat de tare lucreaza muschiul): filtru trece-sus -> valoare absoluta ->
//    netezire. Asta e metoda potrivita pentru acest modul.
//  - Pentru EMG de calitate, varianta corecta pe viitor e un senzor dedicat
//    (ex. MyoWare) sau modificarea filtrelor de pe modul (lipire SMD).
//  - Electrozi: NOI, cu gel (Ag/AgCl), la fiecare sportiv. Pielea curatata cu
//    servetel umed / alcool si uscata. Electrozi vechi = zgomot mare.
//  - Asezare: ROSU si GALBEN pe "burta" muschiului (partea cea mai groasa),
//    la 2-3 cm unul de altul, IN LUNGUL fibrelor. VERDE (referinta) pe os,
//    departe de muschi (genunchi pentru coapsa, cot pentru brat).
//    * genuflexiuni -> cvadriceps (fata coapsei)
//    * flotari      -> triceps (spatele bratului) sau pectoral
//    Un singur AD8232 = un singur muschi; alegeti muschiul exercitiului.
//  - Firele: fixate cu banda pe piele, ca sa nu traga de electrozi la miscare.
//    Miscarea firelor produce cele mai mari artefacte.
//  - Zgomotul de 50 Hz de la priza: laptopul PE BATERIE (si pentru siguranta!),
//    departe de prelungitoare si incarcatoare.
//  - Calibrare: comanda 'C' in Serial Monitor -> 3 s relaxat, 3 s incordat la
//    maxim. Fara calibrare, nivelul se adapteaza singur in timp.
//
//  2) SENZORUL DE PULS (PPG) PENTRU BPM SI R-R
//  -------------------------------------------
//  - PRESIUNEA e cel mai important lucru: apasat prea tare = sangele e impins
//    din deget si semnalul dispare; prea usor = zgomot de la miscare si lumina.
//    Folositi banda velcro sau clipsul de ureche, NU tinut cu mana.
//  - LOBUL URECHII e mai stabil decat degetul cand sportivul se misca.
//  - Feriti senzorul de lumina puternica (soare, lampa): acoperiti-l.
//  - Mainile reci dau semnal slab: incalziti mainile inainte.
//  - Folie transparenta (stickerul din kit) pe fata senzorului: il protejeaza
//    de transpiratie.
//  - Intervalele R-R (IBI) se masoara CORECT DOAR IN REPAUS, nemiscat. In timpul
//    flotarilor/genuflexiunilor semnalul optic e stricat de miscare: masurati
//    pulsul inainte si imediat dupa exercitiu, nu in timpul lui.
//  - Alimentat la 3.3V, ca semnalul sa ramana in domeniul ADC-ului ESP32.
//
//  3) ESP32 (ADC) - OPTIMIZARI DEJA FACUTE IN COD
//  ----------------------------------------------
//  - Doar pini ADC1 (D32-D39): ADC2 nu merge cu WiFi pornit.
//  - WiFi si Bluetooth OPRITE: radioul adauga zgomot in citirile analogice.
//  - Esantionare precisa la 500 Hz cu medie din 4 citiri (oversampling) ->
//    zgomot mai mic. Spre PC se trimit 250 de valori/s (media a 2 esantioane).
//  - RFID-ul ruleaza pe celalalt nucleu al ESP32 (nucleul 0), ca citirea
//    cardului sa nu strice ritmul de esantionare al senzorilor (nucleul 1).
//  - HARDWARE recomandat: un condensator de 100 nF (0.1 uF) intre D34 si GND
//    si unul intre D35 si GND, cat mai aproape de placa (reduc zgomotul ADC).
//
// ============================================================================
//  PROTOCOL PE SERIAL (cand MOD_PLOTTER = false) - compatibil cu aplicatia Python
//  Cand MOD_PLOTTER = true se trimite doar:  Puls:<unda>,Contractie:<0..1023>,BPM:<bpm>
// ============================================================================
//    E,<puls>,<emg>      250/s  semnal brut (emg = -1 cand electrodul e desprins)
//    M,<0..1023>         50/s   nivelul contractiei musculare
//    B,<bpm>,<ibi_ms>    la fiecare bataie de inima detectata (IBI = interval R-R)
//    R,<uid>             card RFID inregistrat (cod hex, ex: R,A1B2C3D4)
//    I,<mesaj>           informatii (card nou, memorie plina, calibrare etc.)
//
//  COMENZI (scrise in Serial Monitor, apoi Enter):
//    C  = calibreaza EMG (3 s relaxat, 3 s incordat)
//    L  = listeaza cardurile memorate
//    X  = sterge toate cardurile memorate
//    Q  = mod "liniste": opreste liniile E (bun pentru citit in Serial Monitor)
// ============================================================================

#include <SPI.h>
#include <MFRC522.h>
#include <Preferences.h>
#include <WiFi.h>
#include <stdarg.h>

// ============================================================================
//  MOD DE AFISARE  <-- schimbati aici
//    true  = SERIAL PLOTTER (Tools -> Serial Plotter, 115200): grafice live cu
//            Puls (unda), Contractie (0..1023) si BPM. Fara text.
//    false = APLICATIA PYTHON: protocolul E / M / B / R / I de mai sus.
// ============================================================================
#define MOD_PLOTTER false

// ---------------------------------------------------------------- pini
const int PULSE_PIN = 36;
const int EMG_PIN   = 35;
const int LO_PLUS   = 32;
const int LO_MINUS  = 33;
const int RFID_SS   = 5;
const int RFID_RST  = 4;

// ---------------------------------------------------------------- RFID
const int MAX_CARDS = 20;                // numarul maxim de carduri memorate
MFRC522 rfid(RFID_SS, RFID_RST);
Preferences prefs;                       // memorie permanenta (ramane si fara curent)
String cards[MAX_CARDS];
int nCards = 0;
SemaphoreHandle_t cardsMutex;

// ---------------------------------------------------------------- esantionare
const unsigned long SAMPLE_US = 2000;    // 500 Hz
const int OVERSAMPLE = 4;                // 4 citiri ADC mediate per esantion
unsigned long nextSample;
bool quietMode = false;

// ---------------------------------------------------------------- EMG
float emgBase = 0, emgEnv = 0;
const float EMG_A_BASE = 0.10f;          // trece-sus ~8 Hz (scoate deriva si miscarea lenta)
const float EMG_A_ENV  = 0.02f;          // netezire anvelopa ~1.6 Hz
float emgRest = 1e9, emgMax = 0;
const float EMG_MIN_SPAN = 8.0f;         // diferenta minima repaus-maxim (evita zgomotul amplificat)
int emgLevel = 0;
unsigned long nextEmgPrint = 0;
// calibrare (fara sa blocheze esantionarea)
enum CalState { CAL_NONE, CAL_SETTLE, CAL_REST, CAL_WAIT, CAL_MAX };
CalState calState = CAL_NONE;
unsigned long calEnd = 0;
double calSum = 0; long calN = 0; float calPeak = 0;

// ---------------------------------------------------------------- puls
float pulseBase = 0, pulseLp = 0, pulseAmp = 0;
const float PULSE_A_BASE = 0.005f;       // trece-sus ~0.4 Hz
const float PULSE_A_LP   = 0.10f;        // trece-jos ~8 Hz
const float PULSE_MIN_AMP = 15.0f;       // sub asta: nu e deget/ureche pe senzor
bool pulseAbove = false;
unsigned long lastBeatMs = 0;
const int IBI_N = 8;
unsigned long ibis[IBI_N];
int ibiCount = 0, ibiPos = 0;
unsigned long nextNoFingerMsg = 0;
int lastBpm = 0;

// ---------------------------------------------------------------- pentru E (250/s)
long accPulse = 0, accEmg = 0;
int accN = 0;
bool accLeadOff = false;

// Mesaje text: doar in modul pentru aplicatie (in Serial Plotter ar strica graficul)
void info(const char *fmt, ...) {
  if (MOD_PLOTTER) return;
  char buf[200];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  Serial.print("I,");
  Serial.println(buf);
}

// ============================================================================
//  ADC cu oversampling
// ============================================================================
int readAvg(int pin) {
  long s = 0;
  for (int i = 0; i < OVERSAMPLE; i++) s += analogRead(pin);
  return s / OVERSAMPLE;
}

// ============================================================================
//  RFID: memorie permanenta
// ============================================================================
void loadCards() {
  prefs.begin("rfid", true);
  nCards = min((int)prefs.getInt("n", 0), MAX_CARDS);   // (int): getInt intoarce int32_t
  for (int i = 0; i < nCards; i++) {
    cards[i] = prefs.getString(("c" + String(i)).c_str(), "");
  }
  prefs.end();
}

int findCard(const String &uid) {
  for (int i = 0; i < nCards; i++) if (cards[i] == uid) return i;
  return -1;
}

int registerCard(const String &uid) {          // intoarce indexul sau -1 daca e plin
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

// Ruleaza pe nucleul 0, separat de esantionare.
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

      // acelasi card tinut pe cititor: o singura data la 3 secunde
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
          info("Memorie plina (%d/%d carduri) - cardul %s NU a fost inregistrat. "
               "Comanda X sterge cardurile.", MAX_CARDS, MAX_CARDS, uid.c_str());
        } else {
          if (isNew) {
            info("Card nou inregistrat: %s (#%d, %d/%d)", uid.c_str(), idx + 1, total, MAX_CARDS);
          } else {
            info("Card cunoscut: %s (#%d)", uid.c_str(), idx + 1);
          }
          if (!MOD_PLOTTER) Serial.printf("R,%s\n", uid.c_str());
        }
      }
    }
    vTaskDelay(pdMS_TO_TICKS(100));
  }
}

// ============================================================================
//  EMG: anvelopa + nivel 0..1023
// ============================================================================
void processEmg(int raw) {
  emgBase += EMG_A_BASE * (raw - emgBase);
  emgEnv  += EMG_A_ENV * (fabsf(raw - emgBase) - emgEnv);

  // calibrare pas cu pas
  if (calState != CAL_NONE) {
    unsigned long now = millis();
    if (calState == CAL_REST) { calSum += emgEnv; calN++; }
    if (calState == CAL_MAX && emgEnv > calPeak) calPeak = emgEnv;
    if (now >= calEnd) {
      if (calState == CAL_SETTLE) {
        info("Calibrare: stai RELAXAT 3 secunde...");
        calState = CAL_REST; calEnd = now + 3000; calSum = 0; calN = 0;
      } else if (calState == CAL_REST) {
        emgRest = calN ? calSum / calN : emgEnv;
        info("Acum INCORDEAZA muschiul la MAXIM 3 secunde!");
        calState = CAL_WAIT; calEnd = now + 500;
      } else if (calState == CAL_WAIT) {
        calState = CAL_MAX; calEnd = now + 3000; calPeak = 0;
      } else if (calState == CAL_MAX) {
        emgMax = max(calPeak, emgRest + EMG_MIN_SPAN);
        if (calPeak - emgRest < EMG_MIN_SPAN) {
          info("Atentie: diferenta mica relaxat/incordat - verifica electrozii.");
        }
        info("Calibrare gata. Repaus=%.1f Maxim=%.1f", emgRest, emgMax);
        calState = CAL_NONE;
      }
    }
  }

  // fara calibrare: repausul urmareste minimul, maximul scade foarte incet
  if (calState == CAL_NONE) {
    if (emgEnv < emgRest) emgRest = emgEnv;
    else emgRest += (emgEnv - emgRest) * 0.00005f;   // urca incet daca semnalul de baza creste
    emgMax = max(emgMax * 0.99998f, emgEnv);
    if (emgMax < emgRest + EMG_MIN_SPAN) emgMax = emgRest + EMG_MIN_SPAN;
  }
  float x = (emgEnv - emgRest) / (emgMax - emgRest);
  emgLevel = constrain((int)(x * 1023), 0, 1023);
}

// ============================================================================
//  PULS: detectia batailor si intervalele R-R (IBI)
// ============================================================================
void processPulse(int raw) {
  pulseBase += PULSE_A_BASE * (raw - pulseBase);
  pulseLp   += PULSE_A_LP * ((raw - pulseBase) - pulseLp);
  float x = pulseLp;

  // amplitudinea semnalului, cu scadere lenta (~2 s)
  pulseAmp = max(pulseAmp * 0.999f, fabsf(x));
  unsigned long now = millis();

  if (pulseAmp < PULSE_MIN_AMP) {
    ibiCount = 0;
    lastBpm = 0;
    if (now >= nextNoFingerMsg) {
      info("Puls: nu detectez degetul/urechea pe senzor");
      nextNoFingerMsg = now + 3000;
    }
    return;
  }

  float thr = 0.5f * pulseAmp;
  bool above = x > thr;
  // bataie = trecere in sus peste prag, la minim 300 ms de precedenta (max 200 BPM)
  if (above && !pulseAbove && now - lastBeatMs > 300) {
    unsigned long ibi = now - lastBeatMs;
    lastBeatMs = now;
    if (ibi >= 300 && ibi <= 2000) {
      // respingem batai false: abatere mai mare de 40% fata de media recenta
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
        if (!MOD_PLOTTER) Serial.printf("B,%d,%lu\n", bpm, ibi);
      }
    }
  }
  pulseAbove = above;
}

// ============================================================================
//  Comenzi din Serial Monitor
// ============================================================================
void handleCommands() {
  while (Serial.available()) {
    char c = toupper(Serial.read());
    if (c == 'C') {
      calState = CAL_SETTLE; calEnd = millis() + 1000;
      info("Pregatire calibrare EMG...");
    } else if (c == 'L') {
      xSemaphoreTake(cardsMutex, portMAX_DELAY);
      info("Carduri memorate: %d/%d", nCards, MAX_CARDS);
      for (int i = 0; i < nCards; i++) info("  #%d  %s", i + 1, cards[i].c_str());
      xSemaphoreGive(cardsMutex);
    } else if (c == 'X') {
      xSemaphoreTake(cardsMutex, portMAX_DELAY);
      clearCards();
      xSemaphoreGive(cardsMutex);
      info("Toate cardurile au fost sterse.");
    } else if (c == 'Q') {
      quietMode = !quietMode;
      info("Mod liniste %s", quietMode ? "PORNIT (fara linii E)" : "OPRIT");
    }
  }
}

// ============================================================================
void setup() {
  Serial.begin(115200);
  delay(300);

  // radioul oprit = mai putin zgomot pe ADC
  WiFi.mode(WIFI_OFF);
  btStop();

  pinMode(LO_PLUS, INPUT);
  pinMode(LO_MINUS, INPUT);
  analogReadResolution(12);                       // 0..4095
  analogSetPinAttenuation(PULSE_PIN, ADC_11db);   // domeniu ~0..3.1 V
  analogSetPinAttenuation(EMG_PIN, ADC_11db);
  emgBase = readAvg(EMG_PIN);
  pulseBase = readAvg(PULSE_PIN);

  cardsMutex = xSemaphoreCreateMutex();
  loadCards();
  SPI.begin(18, 19, 23, RFID_SS);                 // SCK, MISO, MOSI, SS
  rfid.PCD_Init();
  byte v = rfid.PCD_ReadRegister(MFRC522::VersionReg);
  if (v == 0x00 || v == 0xFF) info("RC522 negasit - verifica firele SPI si 3.3V");
  else info("RC522 OK - %d/%d carduri memorate", nCards, MAX_CARDS);
  xTaskCreatePinnedToCore(rfidTask, "rfid", 4096, NULL, 1, NULL, 0);

  info("Readiness Station v2 pornit. Comenzi: C=calibrare EMG, L=carduri, X=sterge carduri, Q=liniste");
  nextSample = micros();
  nextEmgPrint = millis();
}

void loop() {
  // ------------------------------------------------ esantion la 500 Hz
  if ((long)(micros() - nextSample) >= 0) {
    nextSample += SAMPLE_US;
    // daca am ramas mult in urma (ex. dupa o comanda), nu recuperam in rafala
    if ((long)(micros() - nextSample) > 20000) nextSample = micros() + SAMPLE_US;

    int pulse = readAvg(PULSE_PIN);
    bool leadOff = digitalRead(LO_PLUS) || digitalRead(LO_MINUS);
    int emg = readAvg(EMG_PIN);

    processPulse(pulse);
    if (!leadOff) processEmg(emg);
    else emgLevel = 0;

    // 2 esantioane -> o linie E (250/s), ca aplicatia Python sa primeasca FS = 250
    accPulse += pulse; accEmg += emg; accN++;
    accLeadOff |= leadOff;
    if (accN == 2) {
      if (!MOD_PLOTTER && !quietMode) {
        Serial.printf("E,%ld,%ld\n", accPulse / 2, accLeadOff ? -1L : accEmg / 2);
      }
      accPulse = accEmg = 0; accN = 0; accLeadOff = false;
    }
  }

  // ------------------------------------------------ 50 de linii pe secunda
  if (millis() >= nextEmgPrint) {
    nextEmgPrint += 20;
    if (MOD_PLOTTER) {
      // unda de puls normalizata (+-400), ca sa se vada bine langa celelalte
      int pulsePlot = (pulseAmp >= PULSE_MIN_AMP) ? (int)(pulseLp / pulseAmp * 400) : 0;
      Serial.printf("Puls:%d,Contractie:%d,BPM:%d\n", pulsePlot, emgLevel, lastBpm);
    } else {
      Serial.printf("M,%d\n", emgLevel);
    }
  }

  handleCommands();
}
