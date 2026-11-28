import { useEffect, useState } from "react";
import { api } from "../api";
import { CameraIcon } from "../components/icons";
import { CalorieRing, MacroBars } from "../components/Progress";
import { Brand, MealCard, Notice, Spinner } from "../components/ui";
import { WeekChart } from "../components/WeekChart";
import { kcal, localDay, longDate } from "../format";
import { getPending, setPending } from "../pending";
import type { DaySummary, History } from "../types";

export function Home() {
  const [summary, setSummary] = useState<DaySummary | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState("");
  const [pending, setPendingState] = useState(getPending);
  const today = localDay();

  useEffect(() => {
    let active = true;
    api
      .summary(today)
      .then((data) => active && setSummary(data))
      .catch((e: Error) => active && setError(e.message));
    api
      .history(today)
      .then((data) => active && setHistory(data))
      .catch(() => undefined); // the chart is optional: the day summary is what matters
    return () => {
      active = false;
    };
  }, [today]);

  return (
    <div className="page">
      <header className="home-header">
        <Brand />
        <h1>Aujourd'hui</h1>
        <p className="muted capitalize">{longDate(today)}</p>
      </header>

      {pending && (
        <Notice kind="warning">
          <strong>Analyse non enregistrée</strong> {pending.result.dish_name} ({kcal(pending.result.totals.kcal)} kcal)
          ne compte pas encore dans votre journée.{" "}
          <a className="link" href="#/scan">
            Reprendre et enregistrer
          </a>{" "}
          ·{" "}
          <button
            className="link"
            onClick={() => {
              setPending(null);
              setPendingState(null);
            }}
          >
            Ignorer
          </button>
        </Notice>
      )}
      {error && <Notice kind="error">{error}</Notice>}
      {!summary && !error && <Spinner label="Chargement de votre journée…" />}

      {summary && (
        <div className="home-grid">
          <section className="card dashboard" aria-label="Bilan calorique du jour">
            <CalorieRing totals={summary.totals} goal={summary.goals.kcal} />
            <dl className="dashboard-numbers">
              <div>
                <dt>Consommées</dt>
                <dd className="figure">{kcal(summary.totals.kcal)}</dd>
              </div>
              <div>
                <dt>Objectif</dt>
                <dd className="figure">{kcal(summary.goals.kcal)}</dd>
              </div>
            </dl>
            <MacroBars totals={summary.totals} goals={summary.goals} />
            {summary.totals.unmatched_items > 0 && (
              <p className="hint">
                {summary.totals.unmatched_items} ingrédient(s) sans données USDA ne sont pas comptés
              </p>
            )}
          </section>

          <div className="home-side">
            <a className="button full big" href="#/scan">
              <CameraIcon /> Scanner un repas
            </a>

            <section>
              <h2 className="section-title">
                Repas d'aujourd'hui <span className="count figure">{summary.meals.length || ""}</span>
              </h2>
              {summary.meals.length === 0 ? (
                <div className="empty card">
                  <p>Aucun repas enregistré aujourd'hui</p>
                  <p className="muted">Prenez votre repas en photo pour commencer</p>
                </div>
              ) : (
                <div className="meal-list">
                  {summary.meals.map((meal) => (
                    <MealCard key={meal.id} meal={meal} />
                  ))}
                </div>
              )}
            </section>

            {history && <WeekChart history={history} />}
          </div>
        </div>
      )}
    </div>
  );
}
