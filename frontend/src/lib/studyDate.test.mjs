import assert from "node:assert/strict";
import test from "node:test";
import { buildSessionTimestamps, getLocalDateString, isoToLocalDateString } from "./studyDate.ts";

test("getLocalDateString formats YYYY-MM-DD", () => {
  const d = new Date(2027, 0, 5, 14, 30, 0);
  assert.equal(getLocalDateString(d), "2027-01-05");
});

test("today at 00:30 with 90-minute session clamps start to local midnight", () => {
  const ref = new Date(2027, 0, 2, 0, 30, 0, 0);
  const res = buildSessionTimestamps("2027-01-02", 90, ref);
  const start = new Date(res.started_at);
  const end = new Date(res.ended_at);

  assert.equal(isoToLocalDateString(res.started_at), "2027-01-02");
  assert.equal(start.getHours(), 0);
  assert.equal(start.getMinutes(), 0);
  assert.equal(start.getSeconds(), 0);
  assert.equal(end.getTime() - start.getTime(), 90 * 60 * 1000);
});

test("today at 01:00 with 120-minute session clamps start to local midnight", () => {
  const ref = new Date(2027, 0, 2, 1, 0, 0, 0);
  const res = buildSessionTimestamps("2027-01-02", 120, ref);
  const start = new Date(res.started_at);
  const end = new Date(res.ended_at);

  assert.equal(isoToLocalDateString(res.started_at), "2027-01-02");
  assert.equal(start.getHours(), 0);
  assert.equal(start.getMinutes(), 0);
  assert.equal(start.getSeconds(), 0);
  assert.equal(end.getTime() - start.getTime(), 120 * 60 * 1000);
});

test("normal afternoon session preserves referenceNow minus duration", () => {
  const ref = new Date(2027, 0, 2, 16, 0, 0, 0);
  const res = buildSessionTimestamps("2027-01-02", 60, ref);
  const start = new Date(res.started_at);
  const end = new Date(res.ended_at);

  assert.equal(isoToLocalDateString(res.started_at), "2027-01-02");
  assert.equal(start.getHours(), 15);
  assert.equal(start.getMinutes(), 0);
  assert.equal(end.getTime(), ref.getTime());
});

test("historical date uses 12:00 local time and preserves duration", () => {
  const ref = new Date(2027, 0, 2, 16, 0, 0, 0);
  const res = buildSessionTimestamps("2026-12-28", 90, ref);
  const start = new Date(res.started_at);
  const end = new Date(res.ended_at);

  assert.equal(isoToLocalDateString(res.started_at), "2026-12-28");
  assert.equal(start.getHours(), 12);
  assert.equal(start.getMinutes(), 0);
  assert.equal(end.getTime() - start.getTime(), 90 * 60 * 1000);
});
