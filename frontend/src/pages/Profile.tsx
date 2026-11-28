import { useEffect, useState, type FormEvent } from "react";
import { api, getDemoCode, setDemoCode } from "../api";
import { Notice, PageHeader, Spinner, useToast } from "../components/ui";
import type { Goals, Health } from "../types";

const DEFAULT_GOALS: Goals = { kcal: 2000, protein: 100, carbs: 250, fat: 70 };

const FIELDS: { key: keyof Goals; label: string; unit: string; min: number; max: number }[] = [
  { key: "kcal", label: "Calories", unit: "kcal", min: 500, max: 10000 },
  { key: "protein", label: "Protéines", unit: "g", min: 0, max: 500 },
  { key: "carbs", label: "Glucides", unit: "g", min: 0, max: 1500 },
  { key: "fat", label: "Lipides", unit: "g", min: 0, max: 500 },
];

const PROVIDERS: Record<string, string> = { gemini: "Google Gemini", openai: "OpenAI", anthropic: "Anthropic Claude" };

export function Profile({ health }: { health: Health | null }) {
  const toast = useToast();
  const [goals, setGoals] = useState<Record<keyof Goals, string> | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [demo, setDemo] = useState(getDemoCode());

  useEffect(() => {
    api
      .getGoals()
      .then((g) => setGoals(toText(g)))
      .catch((e: Error) => setError(e.message));
  }, []);

  function toText(g: Goals): Record<keyof Goals, string> {
    return { kcal: String(g.kcal), protein: String(g.protein), carbs: String(g.carbs), fat: String(g.fat) };
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!goals) return;
    const values = Object.fromEntries(FIELDS.map((f) => [f.key, Number(goals[f.key].replace(",", "."))])) as unknown as Goals;
    const invalid = FIELDS.find((f) => !Number.isFinite(values[f.key]) || values[f.key] < f.min || values[f.key] > f.max);
    if (invalid) {
      setError(`${invalid.label} : entrez une valeur entre ${invalid.min} et ${invalid.max} ${invalid.unit}.`);
      return;
    }
    setSaving(true);
    setError("");
    try {
      setGoals(toText(await api.setGoals(values)));
      toast("Objectifs enregistrés");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  function saveDemo(event: FormEvent) {
    event.preventDefault();
    setDemoCode(demo.trim());
    toast(demo.trim() ? "Code d'équipe enregistré sur cet appareil" : "Code d'équipe retiré");
  }

  return (
    <div className="page">
      <PageHeader title="Profil" subtitle="Vos objectifs et le fonctionnement des estimations" />
      {error && <Notice kind="error">{error}</Notice>}
      {!goals && !error && <Spinner />}

      <div className="split even">
        {goals && (
          <form className="card stack" onSubmit={save}>
            <h2 className="card-title">Objectifs quotidiens</h2>
            {FIELDS.map((field) => (
              <label className="field inline" key={field.key}>
                <span>{field.label}</span>
                <span className="input-unit">
                  <input
                    inputMode="decimal"
                    value={goals[field.key]}
                    onChange={(e) => setGoals({ ...goals, [field.key]: e.target.value })}
                    required
                  />
                  <span>{field.unit}</span>
                </span>
              </label>
            ))}
            <div className="row">
              <button type="button" className="button secondary" onClick={() => setGoals(toText(DEFAULT_GOALS))}>
                Valeurs par défaut
              </button>
              <button type="submit" className="button" disabled={saving}>
                {saving ? "Enregistrement…" : "Enregistrer"}
              </button>
            </div>
            <p className="hint">Valeurs de démonstration modifiables, pas une recommandation médicale</p>
          </form>
        )}

        <div className="stack">
          <section className="card stack about">
            <h2 className="card-title">À propos des estimations</h2>
            <p>
              Les ingrédients et les portions sont <strong>estimés par une IA</strong> à partir de la photo : ils peuvent être
              inexacts. Les valeurs nutritionnelles sont calculées à partir de <strong>USDA FoodData Central</strong>,
              proportionnellement au poids estimé. Aucune valeur n'est inventée quand un ingrédient n'a pas de correspondance.
            </p>
            <p className="muted">
              Prototype universitaire (SEG 4505). La précision de ce prototype n'a pas été mesurée. L'objectif visé pour le
              produit final est une erreur relative moyenne d'au plus 20 % sur les calories : c'est une cible, pas un résultat
              démontré.
            </p>
            {health ? (
              <ul className="facts">
                <li>Modèle d'IA : {PROVIDERS[health.ai_provider] ?? health.ai_provider}</li>
                <li>Analyses par jour : {health.limits.per_visitor_per_day} par visiteur</li>
                <li>Votre journal est lié à ce navigateur, sans compte ni mot de passe.</li>
              </ul>
            ) : null}
          </section>

          <details className="card advanced">
            <summary>Accès équipe</summary>
            <form className="stack" onSubmit={saveDemo}>
              <label className="field">
                <span>Code d'accès de l'équipe de projet</span>
                <input value={demo} onChange={(e) => setDemo(e.target.value)} autoComplete="off" />
              </label>
              <button className="button secondary" type="submit">
                Enregistrer le code
              </button>
            </form>
          </details>
        </div>
      </div>
    </div>
  );
}
