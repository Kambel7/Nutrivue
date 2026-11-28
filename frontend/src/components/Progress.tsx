import { grams, kcal } from "../format";
import type { Goals, Totals } from "../types";

type Values = { kcal: number | null; protein: number | null; carbs: number | null; fat: number | null };

// Energy per gram (Atwater factors) — used only to split the calorie ring by macronutrient.
const KCAL_PER_GRAM = { protein: 4, carbs: 4, fat: 9 } as const;

const MACROS = [
  { key: "protein", label: "Protéines" },
  { key: "carbs", label: "Glucides" },
  { key: "fat", label: "Lipides" },
] as const;

interface CalorieRingProps {
  totals: Totals;
  goal: number;
}

/**
 * Calories of the day against the goal. The consumed part of the ring is split
 * into three arcs, one per macronutrient, sized by the energy each one brings.
 */
export function CalorieRing({ totals, goal }: CalorieRingProps) {
  const size = 192;
  const radius = 80;
  const circumference = 2 * Math.PI * radius;
  const consumed = totals.kcal;
  const over = consumed > goal;
  const filled = goal > 0 ? Math.min(consumed / goal, 1) * circumference : 0;
  const energy = MACROS.map(({ key }) => (totals[key] ?? 0) * KCAL_PER_GRAM[key]);
  const energySum = energy.reduce((a, b) => a + b, 0);
  const gap = 3;

  let offset = 0;
  const arcs =
    energySum > 0
      ? MACROS.map(({ key }, i) => {
          const length = (filled * energy[i]) / energySum;
          const arc = { key, start: offset, length: length > gap * 2 ? length - gap : length };
          offset += length;
          return arc;
        })
      : [{ key: "accent", start: 0, length: filled }];

  const remaining = Math.round(goal - consumed);
  return (
    <div className="ring" role="img" aria-label={`${kcal(consumed)} kcal consommées sur ${kcal(goal)}`}>
      <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size}>
        <circle cx={size / 2} cy={size / 2} r={radius} className="ring-track" />
        {arcs.map(
          (arc) =>
            arc.length > 0 && (
              <circle
                key={arc.key}
                cx={size / 2}
                cy={size / 2}
                r={radius}
                className={`ring-arc ${arc.key}`}
                strokeDasharray={`${arc.length} ${circumference}`}
                strokeDashoffset={-arc.start}
                transform={`rotate(-90 ${size / 2} ${size / 2})`}
              />
            ),
        )}
      </svg>
      <div className="ring-center">
        <span className={over ? "ring-number over" : "ring-number"}>{kcal(Math.abs(remaining))}</span>
        <span className="ring-label">{over ? "kcal au-dessus de l'objectif" : "kcal restantes"}</span>
      </div>
    </div>
  );
}

export function MacroBars({ totals, goals }: { totals: Totals; goals: Goals }) {
  return (
    <div className="macros">
      {MACROS.map(({ key, label }) => {
        const value = totals[key];
        const goal = goals[key];
        const ratio = goal > 0 ? Math.min(value / goal, 1) : 0;
        return (
          <div className="macro" key={key}>
            <div className="macro-head">
              <span className={`dot ${key}`}>{label}</span>
              <span className="figure muted">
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
              <div className={`bar-fill ${key}`} style={{ transform: `scaleX(${ratio})` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** Compact one-line nutrient summary: 520 kcal · P 30 g · G 60 g · L 12 g */
export function NutrientLine({ values }: { values: Values }) {
  return (
    <span className="nutrient-line">
      <strong className="figure">{kcal(values.kcal)} kcal</strong>
      <span className="dot protein figure">P {grams(values.protein)} g</span>
      <span className="dot carbs figure">G {grams(values.carbs)} g</span>
      <span className="dot fat figure">L {grams(values.fat)} g</span>
    </span>
  );
}

interface NutritionFactsProps {
  /** Who the values are for, e.g. "pour ce repas". */
  scope: string;
  values: Values;
  /** Total weight, shown like the serving size of a real label. */
  portion?: number;
  /** Daily goals: adds a "% objectif" column, like the % daily value of a label. */
  goals?: Goals;
  note?: string | null;
}

/**
 * Totals set like a Canadian "Valeur nutritive" table: thick rules, tabular
 * figures, one row per nutrient. Used wherever a total is shown.
 */
export function NutritionFacts({ scope, values, portion, goals, note }: NutritionFactsProps) {
  const pct = (value: number | null, goal: number) =>
    value == null || goal <= 0 ? "—" : `${Math.round((value / goal) * 100)} %`;
  return (
    <section className="facts-label" aria-label={`Valeur nutritive ${scope}`}>
      <h2 className="fl-title">Valeur nutritive</h2>
      <p className="fl-scope">
        {scope}
        {portion != null && <span className="figure"> ({grams(portion)} g)</span>}
      </p>
      <div className="fl-rule thick" />
      <div className="fl-kcal">
        <span>Calories</span>
        <span className="figure">
          {kcal(values.kcal)}
          {goals && <span className="fl-of"> / {kcal(goals.kcal)}</span>}
        </span>
      </div>
      <div className="fl-rule medium" />
      {goals && <div className="fl-dv">% objectif</div>}
      {MACROS.map(({ key, label }) => (
        <div className="fl-row" key={key}>
          <span>
            <span className={`dot ${key}`} />
            {label} <span className="figure fl-amount">{grams(values[key])} g</span>
          </span>
          {goals && <span className="figure">{pct(values[key], goals[key])}</span>}
        </div>
      ))}
      <div className="fl-rule thick" />
      {note && <p className="fl-note">{note}</p>}
    </section>
  );
}
