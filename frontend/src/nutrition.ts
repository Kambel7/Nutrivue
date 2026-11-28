// Same rules as the backend (backend/app/nutrition.py), used for instant
// recalculation while the user edits a meal. The server recalculates again
// when the meal is saved.
import type { ItemData, Nutrients, Totals } from "./types";

const KEYS = ["kcal", "protein", "carbs", "fat"] as const;

function round1(value: number): number {
  return Math.round(value * 10) / 10;
}

export function scale(per100: Nutrients | null, grams: number): Nutrients {
  if (!per100 || per100.kcal == null) return { kcal: null, protein: null, carbs: null, fat: null };
  const factor = grams / 100;
  const result = {} as Nutrients;
  for (const key of KEYS) {
    const value = per100[key];
    result[key] = value == null ? null : round1(value * factor);
  }
  return result;
}

export function withGrams<T extends ItemData>(item: T, grams: number): T {
  return { ...item, grams, ...scale(item.per100, grams) };
}

export function totals(items: ItemData[]): Totals {
  const sum: Totals = { kcal: 0, protein: 0, carbs: 0, fat: 0, unmatched_items: 0 };
  for (const item of items) {
    if (item.kcal == null) {
      sum.unmatched_items += 1;
      continue;
    }
    for (const key of KEYS) sum[key] += item[key] ?? 0;
  }
  for (const key of KEYS) sum[key] = round1(sum[key]);
  return sum;
}
