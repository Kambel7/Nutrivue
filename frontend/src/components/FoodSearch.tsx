import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../api";
import { kcal } from "../format";
import { scale } from "../nutrition";
import type { UsdaFood } from "../types";
import { CloseIcon, SearchIcon } from "./icons";
import { NutrientLine } from "./Progress";
import { Notice, Spinner } from "./ui";

export interface FoodChoice {
  food: UsdaFood;
  name: string;
  grams: number;
}

interface FoodSearchProps {
  title: string;
  initialQuery: string;
  initialName?: string;
  initialGrams?: number;
  suggestions?: UsdaFood[];
  onChoose: (choice: FoodChoice) => void;
  onClose: () => void;
}

function shortName(description: string): string {
  const first = description.split(",")[0].trim();
  return first.charAt(0).toUpperCase() + first.slice(1).toLowerCase();
}

/** Bottom sheet to find a USDA food, then confirm its display name and weight. */
export function FoodSearch({
  title,
  initialQuery,
  initialName,
  initialGrams,
  suggestions = [],
  onChoose,
  onClose,
}: FoodSearchProps) {
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState<UsdaFood[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<UsdaFood | null>(null);
  const [name, setName] = useState("");
  const [grams, setGrams] = useState(String(initialGrams ?? 100));
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function search(event?: FormEvent) {
    event?.preventDefault();
    if (query.trim().length < 2) {
      setError("Entrez au moins 2 caractères (en anglais, p. ex. « rice cooked »).");
      return;
    }
    setLoading(true);
    setError("");
    try {
      setResults(await api.searchFoods(query.trim()));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  function pick(food: UsdaFood) {
    setSelected(food);
    setName(initialName || shortName(food.description));
  }

  const gramsValue = Number(grams.replace(",", "."));
  const gramsValid = Number.isFinite(gramsValue) && gramsValue > 0 && gramsValue <= 5000;

  function confirm(event: FormEvent) {
    event.preventDefault();
    if (!selected || !gramsValid || !name.trim()) return;
    onChoose({ food: selected, name: name.trim(), grams: Math.round(gramsValue) });
  }

  const list = (foods: UsdaFood[]) => (
    <ul className="food-results">
      {foods.map((food) => (
        <li key={food.fdc_id}>
          <button type="button" onClick={() => pick(food)}>
            <span>{food.description}</span>
            <small className="muted">
              {kcal(food.kcal)} kcal / 100 g · {food.data_type}
            </small>
          </button>
        </li>
      ))}
    </ul>
  );

  return (
    <div className="sheet-backdrop" onClick={onClose}>
      <div className="sheet" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <div className="sheet-head">
          <h2>{title}</h2>
          <button className="icon-button" onClick={onClose} aria-label="Fermer">
            <CloseIcon />
          </button>
        </div>

        {selected ? (
          <form onSubmit={confirm} className="stack">
            <p className="selected-food">
              <span className="muted">Aliment USDA</span>
              <strong>{selected.description}</strong>
            </p>
            <label className="field">
              <span>Nom affiché</span>
              <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required />
            </label>
            <label className="field">
              <span>Quantité (g)</span>
              <input inputMode="decimal" value={grams} onChange={(e) => setGrams(e.target.value)} required />
            </label>
            {gramsValid ? (
              <NutrientLine values={scale(selected, gramsValue)} />
            ) : (
              <Notice kind="warning">Entrez une quantité entre 1 et 5000 g.</Notice>
            )}
            <div className="row">
              <button type="button" className="button secondary" onClick={() => setSelected(null)}>
                Autre aliment
              </button>
              <button type="submit" className="button" disabled={!gramsValid || !name.trim()}>
                Valider
              </button>
            </div>
          </form>
        ) : (
          <>
            <form onSubmit={search} className="search-row">
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ex. : rice cooked, apple raw"
                aria-label="Rechercher un aliment USDA"
              />
              <button type="submit" className="button" aria-label="Rechercher">
                <SearchIcon size={18} />
              </button>
            </form>
            <p className="hint">La base USDA est en anglais : « chicken breast roasted », « broccoli boiled »…</p>
            {error && <Notice kind="error">{error}</Notice>}
            {loading && <Spinner label="Recherche USDA…" />}
            {results &&
              !loading &&
              (results.length ? list(results) : <Notice>Aucun aliment trouvé. Essayez un autre terme.</Notice>)}
            {!results && suggestions.length > 0 && (
              <>
                <h3 className="section-title">Autres correspondances USDA</h3>
                {list(suggestions)}
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
