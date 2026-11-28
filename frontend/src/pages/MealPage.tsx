import { useEffect, useState } from "react";
import { api, apiUrl } from "../api";
import { MealEditor } from "../components/MealEditor";
import { Notice, PageHeader, Spinner, useToast } from "../components/ui";
import type { Meal, MealPayload } from "../types";

/** Details of a saved meal, with editing and deletion. */
export function MealPage({ id, navigate }: { id: string; navigate: (to: string) => void }) {
  const toast = useToast();
  const [meal, setMeal] = useState<Meal | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");

  useEffect(() => {
    api
      .getMeal(id)
      .then(setMeal)
      .catch((e: Error) => setError(e.message));
  }, [id]);

  async function save(payload: MealPayload) {
    setSaving(true);
    setSaveError("");
    try {
      const updated = await api.updateMeal(id, payload);
      toast("Modifications enregistrées");
      navigate(`/journal/${updated.date}`);
    } catch (e) {
      setSaveError((e as Error).message);
      setSaving(false);
    }
  }

  async function remove() {
    if (!meal || !window.confirm(`Supprimer « ${meal.name} » du journal ?`)) return;
    setSaving(true);
    try {
      await api.deleteMeal(id);
      toast("Repas supprimé");
      navigate(`/journal/${meal.date}`);
    } catch (e) {
      setSaveError((e as Error).message);
      setSaving(false);
    }
  }

  return (
    <div className="page">
      <PageHeader
        title={meal?.name ?? "Repas"}
        subtitle="Modifier les portions ou les ingrédients"
        back={() => window.history.back()}
      />
      {error && <Notice kind="error">{error}</Notice>}
      {!meal && !error && <Spinner />}
      {meal && (
        <div className="split">
          <aside className="split-side stack">
            {meal.image_url ? (
              <img className="preview small" src={apiUrl(meal.image_url)} alt={meal.name} />
            ) : (
              <p className="hint">Repas ajouté sans photo</p>
            )}
          </aside>
          <div className="split-main stack">
            <MealEditor
              initial={{
                name: meal.name,
                category: meal.category,
                date: meal.date,
                time: meal.time,
                imageId: meal.image_id,
                items: meal.items,
              }}
              submitLabel="Enregistrer les modifications"
              saving={saving}
              submitError={saveError}
              onSubmit={save}
              onDelete={remove}
            />
          </div>
        </div>
      )}
    </div>
  );
}
