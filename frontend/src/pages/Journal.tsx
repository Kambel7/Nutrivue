import { useEffect, useState } from "react";
import { api } from "../api";
import { MacroBars, NutrientLine } from "../components/Progress";
import { DateNav, MealCard, Notice, PageHeader, Spinner } from "../components/ui";
import { CATEGORIES, dayLabel, kcal, localDay, shiftDay } from "../format";
import type { DaySummary } from "../types";

export function Journal({ day, navigate }: { day?: string; navigate: (to: string) => void }) {
  const current = day ?? localDay();
  const [summary, setSummary] = useState<DaySummary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setSummary(null);
    setError("");
    api
      .summary(current)
      .then((data) => active && setSummary(data))
      .catch((e: Error) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [current]);

  function change(delta: number | string) {
    const next = typeof delta === "string" ? delta : shiftDay(current, delta);
    navigate(`/journal/${next}`);
  }

  return (
    <div className="page">
      <PageHeader title="Journal" />
      <DateNav day={current} label={dayLabel(current)} onChange={change} />
      {current !== localDay() && (
        <button className="button ghost small center-block" onClick={() => navigate("/journal")}>
          Revenir à aujourd'hui
        </button>
      )}

      {error && <Notice kind="error">{error}</Notice>}
      {!summary && !error && <Spinner />}

      {summary && (
        <>
          <section className="card stack" aria-label="Totaux du jour">
            <div className="day-total">
              <span>
                <strong>{kcal(summary.totals.kcal)}</strong> / {kcal(summary.goals.kcal)} kcal
              </span>
              <span className="muted">
                {summary.remaining.kcal >= 0
                  ? `${kcal(summary.remaining.kcal)} restantes`
                  : `${kcal(-summary.remaining.kcal)} au-dessus`}
              </span>
            </div>
            <MacroBars totals={summary.totals} goals={summary.goals} />
          </section>

          {summary.meals.length === 0 && (
            <div className="empty card">
              <p>Aucun repas pour cette journée.</p>
              <a className="button secondary" href="#/scan">
                Scanner un repas
              </a>
            </div>
          )}

          {CATEGORIES.map(({ value, label }) => {
            const meals = summary.meals.filter((meal) => meal.category === value);
            if (!meals.length) return null;
            const categoryTotals = meals.reduce(
              (acc, meal) => ({
                kcal: acc.kcal + meal.totals.kcal,
                protein: acc.protein + meal.totals.protein,
                carbs: acc.carbs + meal.totals.carbs,
                fat: acc.fat + meal.totals.fat,
              }),
              { kcal: 0, protein: 0, carbs: 0, fat: 0 },
            );
            return (
              <section key={value}>
                <div className="category-head">
                  <h2 className="section-title">{label}</h2>
                  <NutrientLine values={categoryTotals} />
                </div>
                <div className="meal-list">
                  {meals.map((meal) => (
                    <MealCard key={meal.id} meal={meal} />
                  ))}
                </div>
              </section>
            );
          })}
        </>
      )}
    </div>
  );
}
