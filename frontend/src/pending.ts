// The last analysis that was not saved yet, kept in memory while the app is
// open. Leaving the scan screen no longer loses it: the home screen offers to
// resume it. Saving the meal or starting over clears it.
import type { MealDraft } from "./components/MealEditor";
import type { AnalysisResult } from "./types";

export interface PendingAnalysis {
  result: AnalysisResult;
  draft: MealDraft;
  image: Blob;
}

let pending: PendingAnalysis | null = null;

export function getPending(): PendingAnalysis | null {
  return pending;
}

export function setPending(value: PendingAnalysis | null): void {
  pending = value;
}
