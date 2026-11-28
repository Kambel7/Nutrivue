import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { CameraIcon, EyeIcon, ImageIcon, ScanIcon, SunIcon, TopViewIcon } from "../components/icons";
import { MealEditor, type MealDraft } from "../components/MealEditor";
import { Notice, PageHeader, Spinner, useToast } from "../components/ui";
import { categoryForTime, kcal, localDay, localTime } from "../format";
import { compressImage } from "../image";
import { getPending, setPending } from "../pending";
import type { AnalysisResult, DaySummary, MealPayload } from "../types";

type Step = "pick" | "preview" | "analyzing" | "result";

export function Scan({ navigate }: { navigate: (to: string) => void }) {
  const toast = useToast();
  // Resume an analysis that was left without being saved.
  const [resumed] = useState(getPending);
  const [step, setStep] = useState<Step>(resumed ? "result" : "pick");
  const [image, setImage] = useState<Blob | null>(resumed?.image ?? null);
  const [preview, setPreview] = useState<string | null>(() => (resumed ? URL.createObjectURL(resumed.image) : null));
  const [result, setResult] = useState<AnalysisResult | null>(resumed?.result ?? null);
  const [draft, setDraft] = useState<MealDraft | null>(resumed?.draft ?? null);
  const [error, setError] = useState("");
  const [saveError, setSaveError] = useState("");
  const [slow, setSlow] = useState(false);
  const [saving, setSaving] = useState(false);
  const [remaining, setRemaining] = useState<number | null>(null);
  const [dragging, setDragging] = useState(false);
  const cameraInput = useRef<HTMLInputElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api
      .usage()
      .then((usage) => setRemaining(usage.remaining_analyses))
      .catch(() => undefined);
  }, []);

  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview);
    },
    [preview],
  );

  async function onFile(file: File | undefined) {
    if (!file) return;
    setError("");
    try {
      const compressed = await compressImage(file);
      setImage(compressed);
      setPreview(URL.createObjectURL(compressed));
      setStep("preview");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function analyze() {
    if (!image) return;
    setStep("analyzing");
    setError("");
    setSlow(false);
    const timer = window.setTimeout(() => setSlow(true), 8000);
    try {
      const data = await api.analyze(image);
      const now = new Date();
      const newDraft: MealDraft = {
        name: data.dish_name,
        category: categoryForTime(now),
        date: localDay(now),
        time: localTime(now),
        imageId: data.image_id,
        items: data.items,
      };
      setResult(data);
      setRemaining(data.remaining_analyses);
      setDraft(newDraft);
      setPending({ result: data, draft: newDraft, image });
      setStep("result");
    } catch (e) {
      setError((e as Error).message);
      // Only the visitor's own daily quota disables the button.
      if (e instanceof ApiError && e.scope === "visitor") setRemaining(0);
      setStep("preview");
    } finally {
      window.clearTimeout(timer);
    }
  }

  async function save(payload: MealPayload) {
    setSaving(true);
    setSaveError("");
    try {
      await api.createMeal(payload);
      setPending(null);
      toast("Repas enregistré dans votre journal");
      navigate("/");
    } catch (e) {
      setSaveError((e as Error).message);
      setSaving(false);
    }
  }

  function restart() {
    setPending(null);
    setStep("pick");
    setImage(null);
    setPreview(null);
    setResult(null);
    setDraft(null);
    setError("");
    setSaveError("");
  }

  // One clear message when USDA failed for the whole meal (e.g. rate limit), instead of one per ingredient.
  const usdaProblem =
    result && result.items.length > 0 && result.items.every((item) => item.match_status === "usda_error")
      ? result.items[0].match_error || "Le service USDA ne répond pas."
      : null;

  const quota =
    remaining === null
      ? null
      : remaining > 0
        ? `${remaining} analyse(s) restante(s) aujourd'hui`
        : "Limite d'analyses atteinte pour aujourd'hui. Le journal reste utilisable.";

  return (
    <div className="page">
      <PageHeader title="Scanner un repas" subtitle="Une photo, puis vous vérifiez les estimations" />

      <input
        ref={cameraInput}
        type="file"
        accept="image/*"
        capture="environment"
        hidden
        onChange={(e) => {
          onFile(e.target.files?.[0]);
          e.target.value = ""; // allow choosing the same photo again
        }}
      />
      <input
        ref={fileInput}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/*"
        hidden
        onChange={(e) => {
          onFile(e.target.files?.[0]);
          e.target.value = ""; // allow choosing the same photo again
        }}
      />

      {error && <Notice kind="error">{error}</Notice>}

      {(step === "pick" || step === "preview" || step === "analyzing") && (
        <div className="scan-layout">
          <div className="scan-main">
            {step === "pick" && (
              <div
                className={`card pick${dragging ? " dragging" : ""}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragging(true);
                }}
                onDragLeave={(e) => {
                  // Moving over a child element also fires dragleave: only reset when leaving the card.
                  if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragging(false);
                  onFile(e.dataTransfer.files?.[0]);
                }}
              >
                <div className="pick-body">
                  <PlateFrame />
                  <p className="pick-text">Photographiez l'assiette entière, par le dessus, sous une bonne lumière</p>
                  <div className="pick-actions">
                    <button className="button full big" onClick={() => cameraInput.current?.click()}>
                      <CameraIcon /> Prendre une photo
                    </button>
                    <button className="button secondary full" onClick={() => fileInput.current?.click()}>
                      <ImageIcon /> Choisir une image
                    </button>
                  </div>
                  <p className="drop-hint">ou glissez une photo ici</p>
                  {quota && <p className="hint center">{quota}</p>}
                </div>
                <ul className="pick-tips" aria-label="Conseils pour une bonne estimation">
                  {TIPS.map(({ icon: Icon, title, text }) => (
                    <li key={title}>
                      <Icon />
                      <span>
                        <strong>{title}</strong>
                        <span className="muted">{text}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {(step === "preview" || step === "analyzing") && preview && (
              <div className="card stack preview-card">
                <div className="viewfinder">
                  <img className="preview" src={preview} alt="Aperçu du repas" />
                </div>
                {step === "analyzing" ? (
                  <div className="analyzing">
                    <Spinner label="Analyse de la photo par l'IA…" />
                    <p className="hint center">
                      {slow
                        ? "Encore quelques secondes… Le serveur gratuit peut prendre jusqu'à une minute pour se réveiller."
                        : "Reconnaissance des ingrédients, puis calcul avec la base USDA."}
                    </p>
                  </div>
                ) : (
                  <>
                    <button className="button full big" onClick={analyze} disabled={remaining === 0}>
                      <ScanIcon /> Analyser le repas
                    </button>
                    <button className="button secondary full" onClick={restart}>
                      Changer de photo
                    </button>
                    {quota && <p className="hint center">{quota}</p>}
                  </>
                )}
              </div>
            )}
          </div>

          <aside className="scan-aside">
            <HowItWorks active={step === "pick" ? 0 : 1} />
            <TodayCard />
          </aside>
        </div>
      )}

      {step === "result" && result && draft && (
        <div className="split">
          <aside className="split-side stack">
            {preview && (
              <div className="viewfinder">
                <img className="preview small" src={preview} alt="Repas analysé" />
              </div>
            )}
            <Notice>
              <strong>Estimations IA</strong> {result.disclaimer}
            </Notice>
            {usdaProblem && (
              <Notice kind="error">
                <strong>Calcul nutritionnel impossible pour le moment</strong> {usdaProblem} Les ingrédients reconnus
                restent modifiables ; réessayez l'analyse plus tard.
              </Notice>
            )}
            <p className="hint">Modèle utilisé : {result.model}</p>
          </aside>
          <div className="split-main stack">
            <MealEditor
              initial={draft}
              submitLabel="Enregistrer le repas"
              saving={saving}
              submitError={saveError}
              onSubmit={save}
            />
            <button className="button ghost full" onClick={restart}>
              Recommencer avec une autre photo
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

/** Empty state: a plate seen from above, inside the camera's viewfinder. */
function PlateFrame() {
  return (
    <svg className="plate-frame" viewBox="0 0 160 160" width="160" height="160" aria-hidden="true">
      <circle cx="80" cy="80" r="52" className="plate-rim" />
      <circle cx="80" cy="80" r="38" className="plate-well" />
      <path className="plate-food protein" d="M62 66c6-8 18-9 24-2s2 17-8 18-22-8-16-16z" />
      <path className="plate-food carbs" d="M84 86c8-6 20-3 21 6s-9 14-17 11-10-12-4-17z" />
      <path className="plate-food fat" d="M66 92c5-3 11 0 11 5s-6 8-11 6-4-8 0-11z" />
      <path
        className="frame"
        d="M20 44V28a8 8 0 0 1 8-8h16M116 20h16a8 8 0 0 1 8 8v16M140 116v16a8 8 0 0 1-8 8h-16M44 140H28a8 8 0 0 1-8-8v-16"
      />
    </svg>
  );
}

// Photo advice that directly improves the AI's portion estimates.
const TIPS = [
  { icon: TopViewIcon, title: "Vue de dessus", text: "Téléphone à plat, l'assiette entière dans le cadre" },
  { icon: SunIcon, title: "Bonne lumière", text: "Lumière du jour, sans ombre sur les aliments" },
  { icon: EyeIcon, title: "Tout visible", text: "Aucun aliment caché sous un autre" },
];

const STEPS = [
  { title: "Photo", text: "L'assiette entière, prise par le dessus" },
  { title: "Ingrédients", text: "L'IA repère chaque ingrédient visible et estime son poids" },
  { title: "Calories", text: "Calculées avec les valeurs USDA pour 100 g de chaque aliment" },
  { title: "Vérification", text: "Vous corrigez au besoin, puis vous enregistrez le repas" },
];

/** The four steps of an analysis; the current one is highlighted. */
function HowItWorks({ active }: { active: number }) {
  return (
    <section className="card how" aria-label="Comment le calcul fonctionne">
      <h2 className="card-title">Comment Nutrivue calcule</h2>
      <ol className="how-steps">
        {STEPS.map((step, i) => (
          <li key={step.title} className={i === active ? "current" : ""}>
            <span className="how-num figure">{i + 1}</span>
            <span>
              <strong>{step.title}</strong>
              <span className="muted">{step.text}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Where the day stands, so the user sees what this meal will add to. */
function TodayCard() {
  const [summary, setSummary] = useState<DaySummary | null>(null);
  useEffect(() => {
    api
      .summary(localDay())
      .then(setSummary)
      .catch(() => undefined);
  }, []);
  if (!summary) return null;
  const ratio = summary.goals.kcal > 0 ? Math.min(summary.totals.kcal / summary.goals.kcal, 1) : 0;
  return (
    <section className="card today" aria-label="Votre journée">
      <div className="today-head">
        <h2 className="card-title">Aujourd'hui</h2>
        <a className="link" href="#/">
          Voir l'accueil
        </a>
      </div>
      <p className="today-figure figure">
        {kcal(summary.totals.kcal)} <span>/ {kcal(summary.goals.kcal)} kcal</span>
      </p>
      <div className="bar">
        <div className="bar-fill accent" style={{ transform: `scaleX(${ratio})` }} />
      </div>
      <p className="hint">
        {summary.meals.length} repas enregistré(s) ·{" "}
        {summary.remaining.kcal >= 0
          ? `${kcal(summary.remaining.kcal)} kcal restantes`
          : `${kcal(-summary.remaining.kcal)} kcal au-dessus`}
      </p>
    </section>
  );
}
