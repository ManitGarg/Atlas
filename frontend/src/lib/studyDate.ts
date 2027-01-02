/**
 * Timezone-safe helpers for converting between HTML date inputs (YYYY-MM-DD)
 * and ISO timestamps sent to the Study Sessions API.
 */
export function getLocalDateString(date: Date = new Date()): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function isoToLocalDateString(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return getLocalDateString();
  }
  return getLocalDateString(parsed);
}

/**
 * Build UTC ISO started_at/ended_at timestamps for a chosen local study date
 * and duration (in minutes), preserving today's current time when the date is today
 * and using midday (12:00 local) for historical/other dates to avoid DST/midnight shifts.
 */
export function buildSessionTimestamps(
  localDateStr: string,
  durationMinutes: number,
  referenceNow: Date = new Date()
): { started_at: string; ended_at: string } {
  const parts = localDateStr.split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) {
    throw new Error("Please select a valid study date.");
  }
  const [year, month, day] = parts;
  const isToday = localDateStr === getLocalDateString(referenceNow);

  const dayStart = new Date(year, month - 1, day, 0, 0, 0, 0);
  const rawStart = isToday
    ? new Date(referenceNow.getTime() - durationMinutes * 60 * 1000)
    : new Date(year, month - 1, day, 12, 0, 0, 0);
  // Clamp today's start timestamp to local midnight so sessions logged shortly
  // after 00:00 never shift started_at onto the previous day.
  const start = isToday && rawStart.getTime() < dayStart.getTime() ? dayStart : rawStart;
  const end = new Date(start.getTime() + durationMinutes * 60 * 1000);

  return {
    started_at: start.toISOString(),
    ended_at: end.toISOString(),
  };
}
