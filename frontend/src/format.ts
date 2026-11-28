export const APP_NAME = process.env.APP_NAME || "Nutrivue";

import type { Category } from "./types";

export const CATEGORIES: { value: Category; label: string }[] = [
  { value: "breakfast", label: "Petit-déjeuner" },
  { value: "lunch", label: "Repas du midi" },
  { value: "dinner", label: "Repas du soir" },
  { value: "snack", label: "Collation" },
];

export function categoryLabel(category: Category): string {
  return CATEGORIES.find((c) => c.value === category)?.label ?? category;
}

/** Suggested category from the time of day. */
export function categoryForTime(date = new Date()): Category {
  const minutes = date.getHours() * 60 + date.getMinutes();
  if (minutes < 10 * 60 + 30) return "breakfast";
  if (minutes < 15 * 60) return "lunch";
  if (minutes < 17 * 60 + 30) return "snack";
  return "dinner";
}

const whole = new Intl.NumberFormat("fr-CA", { maximumFractionDigits: 0 });
const oneDecimal = new Intl.NumberFormat("fr-CA", { maximumFractionDigits: 1 });

export function kcal(value: number | null | undefined): string {
  return value == null ? "—" : whole.format(value);
}

export function grams(value: number | null | undefined): string {
  return value == null ? "—" : oneDecimal.format(value);
}

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

/** Local calendar day as YYYY-MM-DD (not UTC). */
export function localDay(date = new Date()): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function localTime(date = new Date()): string {
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function parseDay(day: string): Date {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function shiftDay(day: string, delta: number): string {
  const date = parseDay(day);
  date.setDate(date.getDate() + delta);
  return localDay(date);
}

export function dayLabel(day: string): string {
  const today = localDay();
  if (day === today) return "Aujourd'hui";
  if (day === shiftDay(today, -1)) return "Hier";
  if (day === shiftDay(today, 1)) return "Demain";
  const label = parseDay(day).toLocaleDateString("fr-CA", { weekday: "long", day: "numeric", month: "long" });
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export function longDate(day: string): string {
  return parseDay(day).toLocaleDateString("fr-CA", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}
