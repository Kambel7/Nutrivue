export type Category = "breakfast" | "lunch" | "dinner" | "snack";

export interface Nutrients {
  kcal: number | null;
  protein: number | null;
  carbs: number | null;
  fat: number | null;
}

export interface Totals {
  kcal: number;
  protein: number;
  carbs: number;
  fat: number;
  unmatched_items: number;
}

export interface Goals {
  kcal: number;
  protein: number;
  carbs: number;
  fat: number;
}

export interface UsdaFood {
  fdc_id: number;
  description: string;
  data_type: string;
  kcal: number;
  protein: number | null;
  carbs: number | null;
  fat: number | null;
}

/** An ingredient as returned by the analysis or stored in a meal. */
export interface ItemData extends Nutrients {
  id?: string;
  name: string;
  source: "ai" | "manual";
  fdc_id: number | null;
  usda_description: string | null;
  grams: number;
  ai_grams: number | null;
  per100: Nutrients | null;
  confidence?: "high" | "medium" | "low";
  usda_query?: string;
  match_status?: "matched" | "unmatched" | "usda_error";
  /** Why the USDA search failed (match_status "usda_error"). */
  match_error?: string | null;
  alternatives?: UsdaFood[];
}

export interface AnalysisResult {
  dish_name: string;
  model: string;
  image_id: string;
  image_url: string;
  items: ItemData[];
  totals: Totals;
  remaining_analyses: number | null;
  disclaimer: string;
}

export interface Meal {
  id: string;
  date: string;
  time: string;
  category: Category;
  name: string;
  image_id: string | null;
  image_url: string | null;
  items: ItemData[];
  totals: Totals;
}

export interface DaySummary {
  date: string;
  goals: Goals;
  totals: Totals;
  remaining: Goals;
  progress: Goals;
  meals: Meal[];
}

export interface MealPayload {
  category: Category;
  date: string;
  time: string;
  name: string;
  image_id: string | null;
  items: {
    name: string;
    fdc_id: number | null;
    grams: number;
    source: "ai" | "manual";
    ai_grams: number | null;
  }[];
}

export interface Health {
  status: string;
  database: string;
  ai_provider: string;
  ai_configured: boolean;
  usda_key: string;
  limits: { per_visitor_per_day: number; per_ip_per_day: number; server_per_day: number };
}

export interface History {
  goal: number;
  days: { date: string; kcal: number }[];
}
