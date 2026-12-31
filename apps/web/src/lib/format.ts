/** One format for every figure and instant on screen. */

const COUNT = new Intl.NumberFormat("en-US");

export function count(value: number): string {
  return COUNT.format(value);
}

/** A count with its noun in the right number: "1 event", "2 events", "1,500 times". */
export function counted(value: number, one: string, many = `${one}s`): string {
  return `${count(value)} ${value === 1 ? one : many}`;
}

/** "2026-03-02 09:00:00 UTC": unambiguous, sortable, independent of the viewer's zone. */
export function instant(value: string | null | undefined): string {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return `${date.toISOString().slice(0, 19).replace("T", " ")} UTC`;
}

export function bytes(value: number): string {
  const units = ["B", "KB", "MB", "GB"];
  let size = value;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return `${unit === 0 ? size : size.toFixed(1)} ${units[unit]}`;
}

export function shortHash(sha256: string): string {
  return sha256.slice(0, 12);
}

const MS = 1_000;
const SECOND = 1_000_000;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/**
 * A duration given in microseconds, in at most two units, rounded to the smaller one:
 * "0 s", "7 µs", "850 ms", "12.5 s", "4 min 30 s", "2 h 5 min", "3 d 4 h". Under a
 * second the unit is µs or ms; under a minute, tenths of a second.
 */
export function duration(microseconds: number): string {
  const us = Math.max(0, Math.round(microseconds));
  if (us === 0) return "0 s";
  if (us < MS) return `${us} µs`;
  if (us < SECOND) return `${Math.round(us / MS)} ms`;
  if (us < MINUTE) {
    const tenths = Math.round(us / (SECOND / 10));
    if (tenths < 600) return `${tenths % 10 === 0 ? tenths / 10 : (tenths / 10).toFixed(1)} s`;
  }
  if (us < HOUR) {
    const seconds = Math.round(us / SECOND);
    if (seconds < 3600) return pair(Math.floor(seconds / 60), "min", seconds % 60, "s");
  }
  if (us < DAY) {
    const minutes = Math.round(us / MINUTE);
    if (minutes < 1440) return pair(Math.floor(minutes / 60), "h", minutes % 60, "min");
  }
  const hours = Math.round(us / HOUR);
  return pair(Math.floor(hours / 24), "d", hours % 24, "h");
}

const UNITS: [number, string][] = [
  [DAY, "d"],
  [HOUR, "h"],
  [MINUTE, "min"],
  [SECOND, "s"],
  [MS, "ms"],
  [1, "µs"],
];

/**
 * A duration given in microseconds, with nothing rounded away: every unit that is not zero,
 * largest first, as in "1 h 1 µs" and "3 d 29 min". Zero is "0 s".
 */
export function exactDuration(microseconds: number): string {
  let rest = Math.max(0, Math.round(microseconds));
  const words: string[] = [];
  for (const [size, unit] of UNITS) {
    const whole = Math.floor(rest / size);
    if (whole > 0) words.push(`${count(whole)} ${unit}`);
    rest %= size;
  }
  return words.length > 0 ? words.join(" ") : "0 s";
}

function pair(major: number, majorUnit: string, minor: number, minorUnit: string): string {
  return minor === 0 ? `${count(major)} ${majorUnit}` : `${count(major)} ${majorUnit} ${minor} ${minorUnit}`;
}

/** A share as a percentage with one decimal, from exact counts: "12.5%", "0%". */
export function share(part: number, whole: number): string {
  if (whole === 0) return "-";
  const tenths = Math.round((part * 1000) / whole);
  return `${tenths % 10 === 0 ? tenths / 10 : (tenths / 10).toFixed(1)}%`;
}

/**
 * A duration in one unit, for labels on the drawing: "0 s", "850 ms", "12 s", "53 min",
 * "2.3 h", "14 h", "1.1 d", "25 d". Tenths below 10 h and 10 d, whole numbers above.
 */
export function shortDuration(microseconds: number): string {
  const us = Math.max(0, Math.round(microseconds));
  if (us === 0) return "0 s";
  if (us < MS) return "<1 ms";
  // The unit is chosen after rounding: 59.6 s is "1 min", never "60 s".
  if (Math.round(us / MS) < 1000) return `${Math.round(us / MS)} ms`;
  if (Math.round(us / SECOND) < 60) return `${Math.round(us / SECOND)} s`;
  if (Math.round(us / MINUTE) < 60) return `${Math.round(us / MINUTE)} min`;
  const tenth = (value: number) => (value < 9.95 ? value.toFixed(1) : String(Math.round(value)));
  if (Math.round(us / HOUR) < 24) return `${tenth(us / HOUR)} h`;
  return `${tenth(us / DAY)} d`;
}
