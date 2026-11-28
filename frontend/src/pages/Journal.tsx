import { useEffect, useState } from "react";
import { api } from "../api";
import { NutrientLine, NutritionFacts } from "../components/Progress";
import { DateNav, MealCard, Notice, PageHeader, Spinner } from "../components/ui";
import { WeekChart } from "../components/WeekChart";
import { CATEGORIES, dayLabel, kcal, localDay, shiftDay } from "../format";
import type { DaySummary, History } from "../types";

export function Journal({ day, navigate }: { day?: string; navigate: (to: string) => void }) {
  const current = day ?? localDay();
  const [summary, setSummary] = useState<DaySummary | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState("");
  const today = localDay();
  // The chart shows the last 7 days while the open day is among them, otherwise a week around that day.
  const chartEnd = current > today ? current : current >= shiftDay(today, -6) ? today : shiftDay(current, 3);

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

  useEffect(() => {
    let active = true;
    api
      .history(chartEnd)
      .then((data) => active && setHistory(data))
      .catch(() => undefined); // optional: the day itself is what matters
    return () => {
      active = false;
    };
  }, [chartEnd]);

  function change(delta: number | string) {
    const next = typeof delta === "string" ? delta : shiftDay(current, delta);
    navigate(`/journal/${next}`);
  }

  return (
    <div className="page">
      <PageHeader title="Journal" />

      {error && <Notice kind="error">{error}</Notice>}

      <div className="split">
        <aside className="split-side stack">
          <DateNav day={current} label={dayLabel(current)} onChange={change} />
          {current !== localDay() && (
            <button className="button ghost small center-block" onClick={() => navigate("/journal")}>
              Revenir à aujourd'hui
            </button>
          )}
          {summary && (
            <NutritionFacts
              scope="pour la journée"
              values={summary.totals}
              goals={summary.goals}
              note={
                summary.remaining.kcal >= 0
                  ? `${kcal(summary.remaining.kcal)} kcal restantes sur l'objectif`
                  : `${kcal(-summary.remaining.kcal)} kcal au-dessus de l'objectif`
              }
            />
          )}
        </aside>

        <div className="split-main stack">
          {!summary && !error && <Spinner />}

          {summary && (
            <>
              {summary.meals.length === 0 && (
                <div className="empty card">
                  <p>Aucun repas pour cette journée</p>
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

          {history && <WeekChart history={history} selected={current} onSelect={(date) => change(date)} />}
        </div>
      </div>
    </div>
  );
}
