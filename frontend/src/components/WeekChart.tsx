import { kcal, localDay, parseDay } from "../format";
import type { History } from "../types";

const longLabel = (date: string) =>
  parseDay(date).toLocaleDateString("fr-CA", { weekday: "long", day: "numeric", month: "long" });
const shortLabel = (date: string) => parseDay(date).toLocaleDateString("fr-CA", { day: "numeric", month: "short" });

/**
 * Calories per day, one bar per day. The highlighted day (today, or the day
 * open in the journal) carries the accent, the other days stay neutral, and a
 * dashed line marks the daily goal. With `onSelect`, each bar opens its day.
 */
export function WeekChart({
  history,
  selected,
  onSelect,
}: {
  history: History;
  selected?: string;
  onSelect?: (date: string) => void;
}) {
  const today = localDay();
  const highlight = selected ?? today;
  const values = history.days.map((d) => d.kcal);
  // Headroom above the tallest bar leaves space for the highlighted value.
  const top = Math.max(history.goal * 1.15, ...values.map((v) => v * 1.2), 1);
  const withMeals = values.filter((v) => v > 0);
  const average = withMeals.length ? withMeals.reduce((a, b) => a + b, 0) / withMeals.length : null;
  const goalPct = (history.goal / top) * 100;
  const first = history.days[0]?.date;
  const last = history.days[history.days.length - 1]?.date;
  const title =
    last === today ? `${history.days.length} derniers jours` : `Du ${shortLabel(first)} au ${shortLabel(last)}`;

  return (
    <section className="card week" aria-label={`Calories par jour : ${title}`}>
      <div className="week-head">
        <h2 className="card-title">{title}</h2>
        <span className="week-legend">
          <span className="week-legend-line" aria-hidden="true" />
          <span>
            Objectif <span className="figure">{kcal(history.goal)}</span> kcal
          </span>
        </span>
      </div>

      <div className="week-plot">
        <div className="week-goal" style={{ bottom: `${goalPct}%` }} aria-hidden="true" />
        {history.days.map(({ date, kcal: value }) => {
          const isHighlighted = date === highlight;
          const label = `${longLabel(date)} : ${kcal(value)} kcal`;
          const content = (
            <>
              {isHighlighted && value > 0 && <span className="week-value figure">{kcal(value)}</span>}
              <span
                className={`week-bar${isHighlighted ? " today" : ""}${value > 0 ? "" : " none"}`}
                style={value > 0 ? { height: `${Math.max((value / top) * 100, 2)}%` } : undefined}
              />
            </>
          );
          return onSelect ? (
            <button
              type="button"
              className="week-col selectable"
              key={date}
              title={label}
              aria-label={label}
              aria-pressed={isHighlighted}
              onClick={() => onSelect(date)}
            >
              {content}
            </button>
          ) : (
            <div className="week-col" key={date} title={label} aria-label={label} role="img">
              {content}
            </div>
          );
        })}
      </div>

      <div className="week-days" aria-hidden="true">
        {history.days.map(({ date }) => {
          const day = parseDay(date);
          return (
            <span className={`week-day${date === highlight ? " today" : ""}`} key={date}>
              {day.toLocaleDateString("fr-CA", { weekday: "short" }).replace(".", "")}
              <span className="figure">{day.getDate()}</span>
            </span>
          );
        })}
      </div>

      <p className="week-foot">
        {average == null ? (
          <span className="muted">Aucun repas enregistré sur cette période</span>
        ) : (
          <>
            <span className="muted">Moyenne</span> <strong className="figure">{kcal(average)}</strong> kcal{" "}
            <span className="muted">
              · sur {withMeals.length} jour{withMeals.length > 1 ? "s" : ""} avec repas
            </span>
          </>
        )}
      </p>
    </section>
  );
}
