import { useEffect, useState } from "react";
import { api } from "../api";
import { CameraIcon } from "../components/icons";
import { CalorieRing, MacroBars } from "../components/Progress";
import { MealCard, Notice, Spinner } from "../components/ui";
import { kcal, localDay, longDate } from "../format";
import type { DaySummary } from "../types";

const APP_NAME = process.env.APP_NAME || "Journal alimentaire IA";

export function Home() {
  const [summary, setSummary] = useState<DaySummary | null>(null);
  const [error, setError] = useState("");
  const today = localDay();

  useEffect(() => {
    let active = true;
    api
      .summary(today)
      .then((data) => active && setSummary(data))
      .catch((e: Error) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [today]);

  return (
    <div className="page">
      <header className="home-header">
        <div>
          <p className="eyebrow">{APP_NAME}</p>
          <h1>Aujourd'hui</h1>
          <p className="muted capitalize">{longDate(today)}</p>
        </div>
      </header>

      {error && <Notice kind="error">{error}</Notice>}
      {!summary && !error && <Spinner label="Chargement de votre journée…" />}

      {summary && (
        <>
          <section className="card dashboard" aria-label="Bilan calorique du jour">
            <CalorieRing consumed={summary.totals.kcal} goal={summary.goals.kcal} />
            <div className="dashboard-numbers">
              <div>
                <span className="muted">Consommées</span>
                <strong>{kcal(summary.totals.kcal)}</strong>
              </div>
              <div>
                <span className="muted">Objectif</span>
                <strong>{kcal(summary.goals.kcal)}</strong>
              </div>
            </div>
            <MacroBars totals={summary.totals} goals={summary.goals} />
            {summary.totals.unmatched_items > 0 && (
              <p className="hint">{summary.totals.unmatched_items} ingrédient(s) sans données USDA ne sont pas comptés.</p>
            )}
          </section>

          <a className="button full big" href="#/scan">
            <CameraIcon /> Scanner un repas
          </a>

          <section>
            <h2 className="section-title">Repas d'aujourd'hui</h2>
            {summary.meals.length === 0 ? (
              <div className="empty card">
                <p>Aucun repas enregistré aujourd'hui.</p>
                <p className="muted">Prenez votre repas en photo pour commencer.</p>
              </div>
            ) : (
              <div className="meal-list">
                {summary.meals.map((meal) => (
                  <MealCard key={meal.id} meal={meal} />
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
