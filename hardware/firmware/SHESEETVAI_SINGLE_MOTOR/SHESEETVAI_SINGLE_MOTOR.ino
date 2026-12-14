// Isolated bench ONLY. Secure and mechanically uncouple BOTH motors from the gate.
// Existing STEP/DIR pins. No gate protocol, automatic moves, ENA or combined test.
// A direction level cannot establish shaft direction without observing the motor.
#include <Arduino.h>
#include <string.h>
#if !defined(ARDUINO_AVR_UNO) && !defined(ARDUINO_AVR_MEGA2560)
#error "Select the verified Uno R3 or Mega 2560 board"
#endif

const byte STEP_PIN[] = {6, 8}, DIR_PIN[] = {7, 9};
const byte TRIG_PIN[] = {10, 12}, ECHO_PIN[] = {11, 13};
const byte PULSES = 40;
char line[32];
byte used = 0;
bool overflowed = false, unlocked = false;
unsigned long unlockedAt = 0;

void sensors() {
  // Poll independently of the operating firmware's pin-change interrupts.
  for (byte n = 0; n < 5; ++n) {
    for (byte i = 0; i < 2; ++i) {
      digitalWrite(TRIG_PIN[i], LOW);
      delayMicroseconds(3);
      digitalWrite(TRIG_PIN[i], HIGH);
      delayMicroseconds(10);
      digitalWrite(TRIG_PIN[i], LOW);
      unsigned long width = pulseIn(ECHO_PIN[i], HIGH, 30000UL);
      Serial.print(i == 0 ? F("A D11 ") : F("B D13 "));
      if (!width) Serial.println(F("NO_COMPLETE_ECHO"));
      else {
        Serial.print(width);
        Serial.print(F(" us, approx cm="));
        Serial.println(width / 58UL);
      }
      delay(70);
    }
  }
}

void jog(byte i, byte level) {
  Serial.print(F("START M")); Serial.print(i + 1);
  Serial.print(F(" STEP=D")); Serial.print(STEP_PIN[i]);
  Serial.print(F(" DIR=D")); Serial.print(DIR_PIN[i]);
  Serial.println(level ? F(" HIGH") : F(" LOW"));
  Serial.flush();
  digitalWrite(DIR_PIN[i], level);
  delay(10);
  for (byte p = 0; p < PULSES; ++p) {
    digitalWrite(STEP_PIN[i], HIGH);
    delayMicroseconds(20);
    digitalWrite(STEP_PIN[i], LOW);
    delay(12);
  }
  Serial.println(F("DONE 40 pulses commanded. Verify shaft motion separately."));
}

void handleLine() {
  bool allowed = unlocked && millis() - unlockedAt < 15000UL;
  unlocked = false;
  if (overflowed) { Serial.println(F("REJECTED")); return; }
  if (!strcmp(line, "SENSORS")) { sensors(); return; }
  if (!strcmp(line, "DETACHED")) {
    unlockedAt = millis();
    unlocked = true;
    Serial.println(F("ONE JOG within 15s: M1 HIGH, M1 LOW, M2 HIGH or M2 LOW"));
    return;
  }
  if (!allowed) { Serial.println(F("LOCKED. Detached bench only.")); return; }
  if (!strcmp(line, "M1 HIGH")) jog(0, HIGH);
  else if (!strcmp(line, "M1 LOW")) jog(0, LOW);
  else if (!strcmp(line, "M2 HIGH")) jog(1, HIGH);
  else if (!strcmp(line, "M2 LOW")) jog(1, LOW);
  else Serial.println(F("REJECTED"));
}

void setup() {
  for (byte i = 0; i < 2; ++i) {
    digitalWrite(STEP_PIN[i], LOW);
    pinMode(STEP_PIN[i], OUTPUT);
    pinMode(DIR_PIN[i], OUTPUT);
    pinMode(TRIG_PIN[i], OUTPUT);
    pinMode(ECHO_PIN[i], INPUT);
  }
  Serial.begin(9600);
  Serial.println(F("BENCH READY - LOCKED. Send SENSORS. No gate control."));
}

void loop() {
  if (unlocked && millis() - unlockedAt >= 15000UL) unlocked = false;
  if (!Serial.available()) return;
  int c = Serial.read();
  if (c == '\r') return;
  if (c == '\n') {
    line[used] = 0;
    handleLine();
    used = 0;
    overflowed = false;
  } else if (c < 32 || c > 126 || used >= sizeof(line) - 1) overflowed = true;
  else line[used++] = (char)c;
}
