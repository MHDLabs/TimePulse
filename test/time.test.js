import test from "node:test";
import assert from "node:assert/strict";
import { getTehranTime } from "../src/time.js";

test("formats time as 24-hour Tehran time", () => {
  // 2026-01-01 00:00 UTC is 03:30 in Tehran.
  assert.equal(getTehranTime(new Date("2026-01-01T00:00:00.000Z")), "03:30");
});

test("handles midnight as 00, never 24", () => {
  // 20:30 UTC is 00:00 in Tehran on the following day.
  assert.equal(getTehranTime(new Date("2026-01-01T20:30:00.000Z")), "00:00");
});

test("uses standard ASCII digits for cross-device compatibility", () => {
  const time = getTehranTime(new Date("2026-01-01T00:00:00.000Z"));
  assert.match(time, /^[0-9]{2}:[0-9]{2}$/);
});
