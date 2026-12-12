import test from "node:test";
import assert from "node:assert/strict";
import { MAJOR_THRESHOLD, recordSeverity, studentSeverity } from "./severity.js";

test("student status uses exact thresholds: 0 green, 1-2 yellow, 3+ red", () => {
  assert.equal(MAJOR_THRESHOLD, 3);
  assert.equal(studentSeverity(0).level, "green");
  assert.equal(studentSeverity(1).level, "yellow");
  assert.equal(studentSeverity(2).level, "yellow");
  assert.equal(studentSeverity(3).level, "red");
  assert.equal(studentSeverity(7).level, "red");
  assert.equal(studentSeverity(undefined).level, "green");
});

test("an official record is never green", () => {
  assert.equal(recordSeverity(1).level, "yellow");
  assert.equal(recordSeverity(2).level, "yellow");
  assert.equal(recordSeverity(3).level, "red");
  assert.equal(recordSeverity(0).level, "yellow");
});
