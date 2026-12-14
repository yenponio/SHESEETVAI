/*
  SHESEETVAI_GATE_TEST  -  protocol BENCH_GATE_V1  (rebuilt 2026-11-28)

  The original sketch was lost. This version was rebuilt from the protocol that
  backend/students/management/commands/gate_bridge.py, gate_protocol.py and
  gate.py expect, and from the pin assignments recorded in docs/WORKFLOW_UPDATE.md.

  Hardware (Arduino Uno, USB at 9600 baud):
    TB6600 #1  STEP D6  DIR D7
    TB6600 #2  STEP D8  DIR D9
    HC-SR04 A (outside)  TRIG D10  ECHO D11
    HC-SR04 B (inside)   TRIG D12  ECHO D13

  PC -> Uno (newline terminated):
    ARM          motors are at CLOSED; calibrate sensor backgrounds
    OPEN <id>    open for access attempt <id>
    STATUS       one-line status (the bridge sends this every second)
    CLOSE        operator: cancel an open/uncertain passage (sensors must be clear)
    SENSORS      tuning aid for Serial Monitor (distances and thresholds)
    MOTOR_TEST   bench check in Serial Monitor: both motors turn a little and return

  Uno -> PC:
    READY BENCH_GATE_V1, ARMED_CLOSED_REFERENCE,
    STATUS mode=<m> path=<p> A=<0|1> B=<0|1> position=<steps> fault=0,
    OPENING <id>, OPEN_ESTIMATED <id>, AT_A <id>, BOTH_DETECTED <id>, AT_B <id>,
    ENTERED <id>, WALKED_AWAY <id>, PASSAGE_UNCERTAIN <id>, CANCELLED <id>,
    CLOSING <id>, CLOSE_PAUSED <id>, CLOSED_ESTIMATED <id>,
    ERROR SENSOR_UNKNOWN, ERROR START_OUTSIDE_AT_A,
    ERROR UNARMED_OR_BUSY, ERROR INVALID_ID

  Passage rule: start at A -> A+B together -> B only -> both clear = ENTERED.
  Ending at A = WALKED_AWAY. Anything else = PASSAGE_UNCERTAIN (gate stays open
  until the operator clears both sensors and types CLOSE in the bridge window).
  Closing pauses while either sensor detects someone. Positions are estimated
  (no limit switches); there is no automatic close timeout.
*/

#include <Arduino.h>

// ---------------- Pins (do not change; matches the documented wiring) -------
const uint8_t M1_STEP = 6, M1_DIR = 7;
const uint8_t M2_STEP = 8, M2_DIR = 9;
const uint8_t A_TRIG = 10, A_ECHO = 11;   // ECHO A = PB3 / PCINT3
const uint8_t B_TRIG = 12, B_ECHO = 13;   // ECHO B = PB5 / PCINT5

// ---------------- Tuning (safe to adjust on the bench) ----------------------
const long OPEN_STEPS = 1600;                 // motor travel CLOSED -> OPEN
// Speed ramp: each move starts slowly, accelerates over RAMP_STEPS, slows
// again before stopping. Steppers stall (hum without turning) if started too fast.
const unsigned long START_INTERVAL_US = 4000; // 250 steps/s at start and end of a move
const unsigned long CRUISE_INTERVAL_US = 2000;// 500 steps/s top speed (~3.6 s full travel)
const long RAMP_STEPS = 200;
const unsigned int STEP_PULSE_US = 20;        // STEP high time (TB6600 needs >= 2.5 us)
const long TEST_STEPS = 400;                  // MOTOR_TEST travel, out and back
const uint8_t M1_OPEN_DIR = HIGH;             // swap if motor 1 opens backwards
const uint8_t M2_OPEN_DIR = LOW;              // swap if motor 2 opens backwards
const int PRESENCE_MAX_CM = 60;               // never detect farther than this
const int BACKGROUND_MARGIN_CM = 15;          // must be this much closer than background
const int PRESENCE_MIN_CM = 5;
const uint8_t DEBOUNCE_SAMPLES = 3;           // consecutive readings to change state
const unsigned long CLEAR_CONFIRM_MS = 800;   // both sensors clear this long = "clear"
const bool REQUIRE_AT_A_TO_OPEN = true;       // student must stand at A when OPEN arrives
const unsigned long PING_GAP_MS = 35;         // alternate A/B pings (each sensor every 70 ms)
const uint8_t MISSING_LIMIT = 6;              // pings without echo -> sensor unknown

// ---------------- Constants -------------------------------------------------
const char PROTOCOL_READY[] = "READY BENCH_GATE_V1";
const int FAR_CM = 999;
const unsigned long MAX_ECHO_US = 25000;      // beyond ~4.3 m = nothing there
const uint8_t RING = 7;

enum Mode : uint8_t { UNARMED = 0, IDLE = 1, OPENING = 2, OPEN = 3,
                      CLOSING = 4, WAIT_OPERATOR = 5, CLOSE_PAUSE = 6 };
enum Zone : uint8_t { Z_NONE = 0, Z_A = 1, Z_BOTH = 2, Z_B = 3 };

// ---------------- Ultrasonic sensors (interrupt-timed, non-blocking) --------
struct Sensor {
  uint8_t trig;
  int distCm = FAR_CM;
  int thresholdCm = PRESENCE_MAX_CM;
  bool present = false;
  uint8_t agree = 0;
  uint8_t missing = MISSING_LIMIT;   // unknown until the first echo
  int ring[RING];
  uint8_t ringCount = 0, ringPos = 0;
};
Sensor sensors[2];

volatile unsigned long riseUs[2], widthUs[2];
volatile bool gotRise[2], gotWidth[2];
volatile uint8_t lastPinB;

static inline void echoEdge(uint8_t i, bool high, unsigned long t) {
  if (high) { riseUs[i] = t; gotRise[i] = true; }
  else if (gotRise[i] && !gotWidth[i]) { widthUs[i] = t - riseUs[i]; gotWidth[i] = true; }
}

ISR(PCINT0_vect) {
  uint8_t now = PINB;
  uint8_t changed = now ^ lastPinB;
  lastPinB = now;
  unsigned long t = micros();
  if (changed & _BV(PB3)) echoEdge(0, now & _BV(PB3), t);
  if (changed & _BV(PB5)) echoEdge(1, now & _BV(PB5), t);
}

bool sensorUnknown(uint8_t i) { return sensors[i].missing >= MISSING_LIMIT; }
// Fail safe: a sensor that stopped answering counts as "someone is there".
bool occupied(uint8_t i) { return sensorUnknown(i) || sensors[i].present; }

void recordReading(uint8_t i, int cm) {
  Sensor &s = sensors[i];
  s.missing = 0;
  s.distCm = cm;
  s.ring[s.ringPos] = cm;
  s.ringPos = (s.ringPos + 1) % RING;
  if (s.ringCount < RING) s.ringCount++;
  bool raw = cm < s.thresholdCm;
  if (raw != s.present) {
    if (++s.agree >= DEBOUNCE_SAMPLES) { s.present = raw; s.agree = 0; }
  } else {
    s.agree = 0;
  }
}

uint8_t nextSensor = 0;
unsigned long lastPingMs = 0;

void serviceSensors() {
  unsigned long nowMs = millis();
  if (nowMs - lastPingMs < PING_GAP_MS) return;
  lastPingMs = nowMs;
  uint8_t i = nextSensor;
  nextSensor ^= 1;

  // Evaluate this sensor's previous ping (sent 2 * PING_GAP_MS ago).
  noInterrupts();
  bool rose = gotRise[i], done = gotWidth[i];
  unsigned long width = widthUs[i];
  gotRise[i] = gotWidth[i] = false;
  interrupts();
  if (done) recordReading(i, width > MAX_ECHO_US ? FAR_CM : (int)(width / 58UL));
  else if (rose) recordReading(i, FAR_CM);           // echo still high = nothing in range
  else if (sensors[i].missing < 255) sensors[i].missing++;

  // Send the next ping.
  uint8_t trig = sensors[i].trig;
  digitalWrite(trig, LOW);
  delayMicroseconds(2);
  digitalWrite(trig, HIGH);
  delayMicroseconds(10);
  digitalWrite(trig, LOW);
}

int median(const Sensor &s) {
  int v[RING];
  uint8_t n = s.ringCount;
  for (uint8_t k = 0; k < n; k++) v[k] = s.ring[k];
  for (uint8_t a = 1; a < n; a++) {
    int x = v[a]; int8_t b = a - 1;
    while (b >= 0 && v[b] > x) { v[b + 1] = v[b]; b--; }
    v[b + 1] = x;
  }
  return v[n / 2];
}

void calibrate() {
  for (uint8_t i = 0; i < 2; i++) {
    Sensor &s = sensors[i];
    int thr = PRESENCE_MAX_CM;
    if (s.ringCount >= 3) {
      int background = median(s);
      if (background - BACKGROUND_MARGIN_CM < thr) thr = background - BACKGROUND_MARGIN_CM;
    }
    if (thr < PRESENCE_MIN_CM) thr = PRESENCE_MIN_CM;
    s.thresholdCm = thr;
    s.present = s.distCm < thr;
    s.agree = 0;
  }
}

// ---------------- Motors (non-blocking STEP/DIR) ----------------------------
Mode mode = UNARMED;
long position = 0;                 // 0 = CLOSED, OPEN_STEPS = OPEN (estimated)
unsigned long lastStepUs = 0;
long motionStart = 0;              // position where the current move (re)started
unsigned long activeId = 0;

void setDirection(bool opening) {
  digitalWrite(M1_DIR, opening ? M1_OPEN_DIR : !M1_OPEN_DIR);
  digitalWrite(M2_DIR, opening ? M2_OPEN_DIR : !M2_OPEN_DIR);
  delayMicroseconds(20);           // TB6600 DIR setup time
  motionStart = position;
  lastStepUs = micros();
}

unsigned long stepInterval(long target) {
  long done = labs(position - motionStart);
  long left = labs(target - position);
  long k = done < left ? done : left;
  if (k >= RAMP_STEPS) return CRUISE_INTERVAL_US;
  return START_INTERVAL_US - (START_INTERVAL_US - CRUISE_INTERVAL_US) * k / RAMP_STEPS;
}

bool stepToward(long target) {     // returns true when target reached
  if (position == target) return true;
  unsigned long now = micros();
  if (now - lastStepUs < stepInterval(target)) return false;
  lastStepUs = now;
  digitalWrite(M1_STEP, HIGH);
  digitalWrite(M2_STEP, HIGH);
  delayMicroseconds(STEP_PULSE_US);
  digitalWrite(M1_STEP, LOW);
  digitalWrite(M2_STEP, LOW);
  position += (target > position) ? 1 : -1;
  return position == target;
}

// Bench diagnostic for Serial Monitor (the bridge never sends it): turn both
// motors TEST_STEPS in the OPEN direction, pause, and return. Blocking.
void motorTest() {
  long home = position;
  Serial.println(F("MOTOR_TEST START (open direction, then back)"));
  setDirection(true);
  while (!stepToward(home + TEST_STEPS)) {}
  delay(700);
  setDirection(false);
  while (!stepToward(home)) {}
  Serial.println(F("MOTOR_TEST DONE"));
}

// ---------------- Events ----------------------------------------------------
void emit(const char *name) {
  Serial.print(name);
  Serial.print(' ');
  Serial.println(activeId);
}

// ---------------- Passage tracking ------------------------------------------
uint8_t curZone = Z_NONE, lastZone = Z_NONE;
bool sawBoth = false;
unsigned long clearSince = 0;

uint8_t zoneNow() {
  bool a = occupied(0), b = occupied(1);
  if (a && b) return Z_BOTH;
  if (a) return Z_A;
  if (b) return Z_B;
  return Z_NONE;
}

void beginClosing() {
  setDirection(false);
  mode = CLOSING;
  emit("CLOSING");
}

void startPassage() {
  curZone = 255;                   // force the first zone to be reported
  lastZone = REQUIRE_AT_A_TO_OPEN ? Z_A : Z_NONE;
  sawBoth = false;
}

void servicePassage() {
  uint8_t z = zoneNow();
  if (z != curZone) {
    curZone = z;
    if (z == Z_NONE) {
      clearSince = millis();
    } else {
      lastZone = z;
      if (z == Z_BOTH) sawBoth = true;
      emit(z == Z_A ? "AT_A" : z == Z_BOTH ? "BOTH_DETECTED" : "AT_B");
    }
  }
  // Decide only once both sensors stay clear, and only if a passage began.
  if (curZone != Z_NONE || lastZone == Z_NONE) return;
  if (millis() - clearSince < CLEAR_CONFIRM_MS) return;
  if (lastZone == Z_B && sawBoth) { emit("ENTERED"); beginClosing(); }
  else if (lastZone == Z_A)       { emit("WALKED_AWAY"); beginClosing(); }
  else                            { emit("PASSAGE_UNCERTAIN"); mode = WAIT_OPERATOR; }
}

// ---------------- Serial commands -------------------------------------------
char line[33];
uint8_t lineLen = 0;
bool lineOverflow = false;

bool parseId(const char *text, unsigned long &out) {
  uint8_t n = 0;
  unsigned long v = 0;
  for (; text[n]; n++) {
    if (text[n] < '0' || text[n] > '9' || n >= 10) return false;
    v = v * 10 + (text[n] - '0');
  }
  if (n == 0 || v < 1 || v > 2147483647UL) return false;
  out = v;
  return true;
}

void printStatus() {
  uint8_t path = (mode == OPEN || mode == WAIT_OPERATOR) ? (curZone == 255 ? 0 : curZone) : zoneNow();
  Serial.print(F("STATUS mode="));  Serial.print((uint8_t)mode);
  Serial.print(F(" path="));        Serial.print(path);
  Serial.print(F(" A="));           Serial.print(occupied(0) ? 1 : 0);
  Serial.print(F(" B="));           Serial.print(occupied(1) ? 1 : 0);
  Serial.print(F(" position="));    Serial.print(position);
  Serial.println(F(" fault=0"));
}

void handleCommand(char *cmd) {
  if (strcmp(cmd, "STATUS") == 0) { printStatus(); return; }

  if (strcmp(cmd, "ARM") == 0) {
    if (mode != UNARMED && mode != IDLE) { Serial.println(F("ERROR UNARMED_OR_BUSY")); return; }
    calibrate();
    position = 0;
    activeId = 0;
    mode = IDLE;
    Serial.println(F("ARMED_CLOSED_REFERENCE"));
    return;
  }

  if (strncmp(cmd, "OPEN ", 5) == 0) {
    unsigned long id;
    if (!parseId(cmd + 5, id)) { Serial.println(F("ERROR INVALID_ID")); return; }
    if (mode != IDLE) { Serial.println(F("ERROR UNARMED_OR_BUSY")); return; }
    if (sensorUnknown(0) || sensorUnknown(1)) { Serial.println(F("ERROR SENSOR_UNKNOWN")); return; }
    if (REQUIRE_AT_A_TO_OPEN && !(sensors[0].present && !sensors[1].present)) {
      Serial.println(F("ERROR START_OUTSIDE_AT_A"));
      return;
    }
    activeId = id;
    setDirection(true);
    mode = OPENING;
    emit("OPENING");
    return;
  }

  if (strcmp(cmd, "CLOSE") == 0) {
    if (mode != OPEN && mode != WAIT_OPERATOR) { Serial.println(F("CLOSE_IGNORED NO_OPEN_PASSAGE")); return; }
    if (occupied(0) || occupied(1)) { Serial.println(F("CLOSE_BLOCKED CLEAR_BOTH_SENSORS")); return; }
    emit("CANCELLED");
    beginClosing();
    return;
  }

  if (strcmp(cmd, "MOTOR_TEST") == 0) {
    if (mode != UNARMED && mode != IDLE) { Serial.println(F("ERROR BUSY_NOT_TESTED")); return; }
    motorTest();
    return;
  }

  if (strcmp(cmd, "SENSORS") == 0) {
    for (uint8_t i = 0; i < 2; i++) {
      Serial.print(i == 0 ? F("SENSORS A cm=") : F("SENSORS B cm="));
      Serial.print(sensors[i].distCm);
      Serial.print(F(" threshold="));  Serial.print(sensors[i].thresholdCm);
      Serial.print(F(" present="));    Serial.print(sensors[i].present ? 1 : 0);
      Serial.print(F(" unknown="));    Serial.println(sensorUnknown(i) ? 1 : 0);
    }
    return;
  }

  Serial.println(F("ERROR UNKNOWN_COMMAND"));
}

void serviceSerial() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (lineOverflow) Serial.println(F("ERROR LINE_TOO_LONG"));
      else if (lineLen) { line[lineLen] = 0; handleCommand(line); }
      lineLen = 0;
      lineOverflow = false;
    } else if (lineLen < sizeof(line) - 1) {
      line[lineLen++] = c;
    } else {
      lineOverflow = true;
    }
  }
}

// ---------------- Main ------------------------------------------------------
void serviceGate() {
  switch (mode) {
    case OPENING:
      if (stepToward(OPEN_STEPS)) { mode = OPEN; emit("OPEN_ESTIMATED"); startPassage(); }
      break;
    case OPEN:
      servicePassage();
      break;
    case CLOSING:
      if (occupied(0) || occupied(1)) { mode = CLOSE_PAUSE; emit("CLOSE_PAUSED"); clearSince = millis(); break; }
      if (stepToward(0)) { mode = IDLE; emit("CLOSED_ESTIMATED"); activeId = 0; }
      break;
    case CLOSE_PAUSE:
      if (occupied(0) || occupied(1)) clearSince = millis();
      else if (millis() - clearSince >= CLEAR_CONFIRM_MS) { mode = CLOSING; setDirection(false); emit("CLOSING"); }
      break;
    default:
      break;
  }
}

void setup() {
  pinMode(M1_STEP, OUTPUT); pinMode(M1_DIR, OUTPUT);
  pinMode(M2_STEP, OUTPUT); pinMode(M2_DIR, OUTPUT);
  pinMode(A_TRIG, OUTPUT);  pinMode(B_TRIG, OUTPUT);
  pinMode(A_ECHO, INPUT);   pinMode(B_ECHO, INPUT);
  sensors[0].trig = A_TRIG;
  sensors[1].trig = B_TRIG;

  lastPinB = PINB;
  PCMSK0 |= _BV(PCINT3) | _BV(PCINT5);
  PCICR |= _BV(PCIE0);

  Serial.begin(9600);
  // Collect background readings before announcing READY (used by ARM).
  unsigned long start = millis();
  while (millis() - start < 1200) serviceSensors();
  Serial.println(PROTOCOL_READY);
}

void loop() {
  serviceSensors();
  serviceSerial();
  serviceGate();
}
