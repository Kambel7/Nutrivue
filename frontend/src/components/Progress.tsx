import { grams, kcal } from "../format";
import type { Goals, Totals } from "../types";

interface CalorieRingProps {
  consumed: number;
  goal: number;
}

/** Circular progress for calories, with the remaining amount in the middle. */
export function CalorieRing({ consumed, goal }: CalorieRingProps) {
  const radius = 70;
  const circumference = 2 * Math.PI * radius;
  const ratio = goal > 0 ? consumed / goal : 0;
  const over = consumed > goal;
  const dash = Math.min(ratio, 1) * circumference;
  const remaining = Math.round(goal - consumed);
  return (
    <div className="ring" role="img" aria-label={`${kcal(consumed)} kcal consommées sur ${kcal(goal)}`}>
      <svg viewBox="0 0 180 180" width="180" height="180">
        <circle cx="90" cy="90" r={radius} className="ring-track" />
        <circle
          cx="90"
          cy="90"
          r={radius}
          className={over ? "ring-value over" : "ring-value"}
          strokeDasharray={`${dash} ${circumference}`}
          transform="rotate(-90 90 90)"
        />
      </svg>
      <div className="ring-center">
        <span className="ring-number">{kcal(Math.abs(remaining))}</span>
        <span className="ring-label">{over ? "kcal en trop" : "kcal restantes"}</span>
      </div>
    </div>
  );
}

const MACROS = [
  { key: "protein", label: "Protéines", className: "protein" },
  { key: "carbs", label: "Glucides", className: "carbs" },
  { key: "fat", label: "Lipides", className: "fat" },
] as const;

export function MacroBars({ totals, goals }: { totals: Totals; goals: Goals }) {
  return (
    <div className="macros">
      {MACROS.map(({ key, label, className }) => {
        const value = totals[key];
        const goal = goals[key];
        const pct = goal > 0 ? Math.min((value / goal) * 100, 100) : 0;
        return (
          <div className="macro" key={key}>
            <div className="macro-head">
              <span>{label}</span>
              <span className="muted">
                {grams(value)} / {grams(goal)} g
              </span>
            </div>
            <div
              className="bar"
              role="progressbar"
              aria-label={label}
              aria-valuemin={0}
              aria-valuemax={goal}
              aria-valuenow={value}
            >
              <div className={`bar-fill ${className}`} style={{ width: `${pct}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** Compact one-line nutrient summary: "520 kcal · P 30 g · G 60 g · L 12 g". */
export function NutrientLine({
  values,
}: {
  values: { kcal: number | null; protein: number | null; carbs: number | null; fat: number | null };
}) {
  return (
    <span className="nutrient-line">
      <strong>{kcal(values.kcal)} kcal</strong>
      <span className="dot protein">P {grams(values.protein)} g</span>
      <span className="dot carbs">G {grams(values.carbs)} g</span>
      <span className="dot fat">L {grams(values.fat)} g</span>
    </span>
  );
}
