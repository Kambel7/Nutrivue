import { useEffect, useState, type FormEvent } from "react";
import { CATEGORIES, grams as fmtGrams, kcal, localDay } from "../format";
import { totals, withGrams } from "../nutrition";
import type { Category, ItemData, MealPayload } from "../types";
import { FoodSearch, type FoodChoice } from "./FoodSearch";
import { MinusIcon, PlusIcon, TrashIcon } from "./icons";
import { NutrientLine, NutritionFacts } from "./Progress";
import { Notice } from "./ui";

export interface MealDraft {
  name: string;
  category: Category;
  date: string;
  time: string;
  imageId: string | null;
  items: ItemData[];
}

interface EditorItem extends ItemData {
  key: string;
}

interface MealEditorProps {
  initial: MealDraft;
  submitLabel: string;
  saving: boolean;
  /** Error returned by the server when saving, shown next to the button. */
  submitError?: string;
  onSubmit: (payload: MealPayload) => void;
  onDelete?: () => void;
}

type SearchState = { mode: "add" } | { mode: "replace"; key: string } | null;

const CONFIDENCE: Record<string, string> = { high: "confiance élevée", medium: "confiance moyenne", low: "confiance faible" };

let nextKey = 0;
const withKey = (item: ItemData): EditorItem => ({ ...item, key: `item-${nextKey++}` });

export function MealEditor({ initial, submitLabel, saving, submitError, onSubmit, onDelete }: MealEditorProps) {
  const [name, setName] = useState(initial.name);
  const [category, setCategory] = useState<Category>(initial.category);
  const [date, setDate] = useState(initial.date);
  const [time, setTime] = useState(initial.time);
  const [items, setItems] = useState<EditorItem[]>(() => initial.items.map(withKey));
  const [search, setSearch] = useState<SearchState>(null);
  const [error, setError] = useState("");

  const sum = totals(items);
  const replacing = search?.mode === "replace" ? items.find((i) => i.key === search.key) : undefined;

  function setItemGrams(key: string, value: number) {
    const clean = Math.min(Math.max(Math.round(value), 1), 5000);
    setItems((current) => current.map((item) => (item.key === key ? withGrams(item, clean) : item)));
  }

  function remove(key: string) {
    setItems((current) => current.filter((item) => item.key !== key));
  }

  function choose({ food, name: chosenName, grams }: FoodChoice) {
    const per100 = { kcal: food.kcal, protein: food.protein, carbs: food.carbs, fat: food.fat };
    if (search?.mode === "replace" && replacing) {
      setItems((current) =>
        current.map((item) =>
          item.key === replacing.key
            ? withGrams(
                {
                  ...item,
                  name: chosenName,
                  fdc_id: food.fdc_id,
                  usda_description: food.description,
                  per100,
                  match_status: "matched",
                },
                grams,
              )
            : item,
        ),
      );
    } else {
      const added: ItemData = {
        name: chosenName,
        source: "manual",
        fdc_id: food.fdc_id,
        usda_description: food.description,
        per100,
        grams,
        ai_grams: null,
        kcal: null,
        protein: null,
        carbs: null,
        fat: null,
      };
      setItems((current) => [...current, withKey(withGrams(added, grams))]);
    }
    setSearch(null);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!items.length) {
      setError("Ajoutez au moins un ingrédient.");
      return;
    }
    if (!name.trim()) {
      setError("Donnez un nom au repas.");
      return;
    }
    setError("");
    onSubmit({
      name: name.trim(),
      category,
      date,
      time,
      image_id: initial.imageId,
      items: items.map((item) => ({
        name: item.name,
        fdc_id: item.fdc_id,
        grams: item.grams,
        source: item.source,
        ai_grams: item.ai_grams,
      })),
    });
  }

  return (
    <>
      <form className="editor" onSubmit={submit}>
        <div className="card stack">
          <label className="field">
            <span>Nom du repas</span>
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required />
          </label>
          <div className="chips" role="radiogroup" aria-label="Catégorie">
            {CATEGORIES.map((c) => (
              <button
                type="button"
                key={c.value}
                role="radio"
                aria-checked={category === c.value}
                className={category === c.value ? "chip selected" : "chip"}
                onClick={() => setCategory(c.value)}
              >
                {c.label}
              </button>
            ))}
          </div>
          <div className="row">
            <label className="field">
              <span>Date</span>
              <input type="date" value={date} max={localDay()} onChange={(e) => setDate(e.target.value)} required />
            </label>
            <label className="field">
              <span>Heure</span>
              <input type="time" value={time} onChange={(e) => setTime(e.target.value)} required />
            </label>
          </div>
        </div>

        <h2 className="section-title">
          Ingrédients <span className="count figure">{items.length}</span>
        </h2>
        <ul className="items">
          {items.map((item) => (
            <li key={item.key} className="item card">
              <div className="item-head">
                <div>
                  <strong>{item.name}</strong>
                  <span className="meta">
                    {item.source === "ai"
                      ? `Estimé par IA${item.confidence ? ` · ${CONFIDENCE[item.confidence]}` : ""}`
                      : "Ajouté manuellement"}
                  </span>
                </div>
                <button
                  type="button"
                  className="icon-button danger"
                  onClick={() => remove(item.key)}
                  aria-label={`Retirer ${item.name}`}
                >
                  <TrashIcon />
                </button>
              </div>

              {item.per100 ? (
                <p className="usda-line">
                  USDA : {item.usda_description}{" "}
                  <button type="button" className="link" onClick={() => setSearch({ mode: "replace", key: item.key })}>
                    Changer
                  </button>
                </p>
              ) : (
                <Notice kind="warning">
                  {item.match_status === "usda_error"
                    ? `${item.match_error || "Service USDA indisponible."} Valeurs non calculées. `
                    : "Aucune correspondance USDA : valeurs non calculées (aucune valeur inventée). "}
                  <button type="button" className="link" onClick={() => setSearch({ mode: "replace", key: item.key })}>
                    Choisir un aliment USDA
                  </button>
                </Notice>
              )}

              <div className="item-foot">
                <div className="stepper" aria-label={`Quantité de ${item.name}`}>
                  <button type="button" onClick={() => setItemGrams(item.key, item.grams - 10)} aria-label="Moins 10 g">
                    <MinusIcon size={16} />
                  </button>
                  <GramsInput value={item.grams} onChange={(value) => setItemGrams(item.key, value)} />
                  <span className="unit">g</span>
                  <button type="button" onClick={() => setItemGrams(item.key, item.grams + 10)} aria-label="Plus 10 g">
                    <PlusIcon size={16} />
                  </button>
                </div>
                <NutrientLine values={item} />
              </div>
              {item.ai_grams != null && item.ai_grams !== item.grams && (
                <p className="hint">Estimation IA initiale : {fmtGrams(item.ai_grams)} g</p>
              )}
            </li>
          ))}
        </ul>

        <button type="button" className="button secondary full" onClick={() => setSearch({ mode: "add" })}>
          <PlusIcon /> Ajouter un ingrédient
        </button>

        <NutritionFacts
          scope="pour ce repas"
          values={sum}
          portion={items.reduce((total, item) => total + item.grams, 0)}
          note={sum.unmatched_items > 0 ? `Total partiel : ${sum.unmatched_items} ingrédient(s) sans données USDA` : null}
        />

        {(error || submitError) && <Notice kind="error">{error || submitError}</Notice>}

        {/* Always visible: an analysis only counts once the meal is saved. */}
        <div className="actions">
          <span className="actions-total figure">
            {kcal(sum.kcal)} <small>kcal</small>
          </span>
          {onDelete && (
            <button type="button" className="button danger-outline" onClick={onDelete} disabled={saving}>
              Supprimer
            </button>
          )}
          <button type="submit" className="button actions-save" disabled={saving}>
            {saving ? "Enregistrement…" : submitLabel}
          </button>
        </div>
      </form>

      {search && (
        <FoodSearch
          title={replacing ? `Remplacer « ${replacing.name} »` : "Ajouter un ingrédient"}
          initialQuery={replacing?.usda_query ?? ""}
          initialName={replacing?.name}
          initialGrams={replacing?.grams}
          suggestions={replacing?.alternatives?.filter((f) => f.fdc_id !== replacing.fdc_id) ?? []}
          onChoose={choose}
          onClose={() => setSearch(null)}
        />
      )}
    </>
  );
}

/** Number field that lets the user clear and retype freely. */
function GramsInput({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  return (
    <input
      inputMode="numeric"
      value={text}
      onChange={(e) => {
        const digits = e.target.value.replace(/[^0-9]/g, "").slice(0, 4);
        const capped = Number(digits) > 5000 ? "5000" : digits;
        setText(capped);
        if (Number(capped) > 0) onChange(Number(capped));
      }}
      onBlur={() => setText(String(value))}
      aria-label="Grammes"
    />
  );
}
