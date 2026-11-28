import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { CameraIcon, ImageIcon, SparkIcon } from "../components/icons";
import { MealEditor, type MealDraft } from "../components/MealEditor";
import { Notice, PageHeader, Spinner, useToast } from "../components/ui";
import { categoryForTime, localDay, localTime } from "../format";
import { compressImage } from "../image";
import type { AnalysisResult, MealPayload } from "../types";

type Step = "pick" | "preview" | "analyzing" | "result";

export function Scan({ navigate }: { navigate: (to: string) => void }) {
  const toast = useToast();
  const [step, setStep] = useState<Step>("pick");
  const [image, setImage] = useState<Blob | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [draft, setDraft] = useState<MealDraft | null>(null);
  const [error, setError] = useState("");
  const [slow, setSlow] = useState(false);
  const [saving, setSaving] = useState(false);
  const [remaining, setRemaining] = useState<number | null>(null);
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
      setResult(data);
      setRemaining(data.remaining_analyses);
      setDraft({
        name: data.dish_name,
        category: categoryForTime(now),
        date: localDay(now),
        time: localTime(now),
        imageId: data.image_id,
        items: data.items,
      });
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
    setError("");
    try {
      await api.createMeal(payload);
      toast("Repas enregistré dans votre journal");
      navigate("/");
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }

  function restart() {
    setStep("pick");
    setImage(null);
    setPreview(null);
    setResult(null);
    setDraft(null);
    setError("");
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
      <PageHeader title="Scanner un repas" subtitle="Une photo, puis vérifiez les estimations." />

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

      {step === "pick" && (
        <div className="card pick">
          <div className="pick-art">
            <CameraIcon size={40} />
          </div>
          <p>Photographiez votre assiette par le dessus, en entier et bien éclairée.</p>
          <button className="button full big" onClick={() => cameraInput.current?.click()}>
            <CameraIcon /> Prendre une photo
          </button>
          <button className="button secondary full" onClick={() => fileInput.current?.click()}>
            <ImageIcon /> Choisir une image
          </button>
          {quota && <p className="hint center">{quota}</p>}
        </div>
      )}

      {(step === "preview" || step === "analyzing") && preview && (
        <div className="card stack">
          <img className="preview" src={preview} alt="Aperçu du repas" />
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
                <SparkIcon /> Analyser le repas
              </button>
              <button className="button secondary full" onClick={restart}>
                Changer de photo
              </button>
              {quota && <p className="hint center">{quota}</p>}
            </>
          )}
        </div>
      )}

      {step === "result" && result && draft && (
        <>
          {preview && <img className="preview small" src={preview} alt="Repas analysé" />}
          <Notice>
            <strong>Estimations IA.</strong> {result.disclaimer}
          </Notice>
          {usdaProblem && (
            <Notice kind="error">
              <strong>Calcul nutritionnel impossible pour le moment.</strong> {usdaProblem} Les ingrédients reconnus restent
              modifiables ; réessayez l'analyse plus tard.
            </Notice>
          )}
          <MealEditor initial={draft} submitLabel="Enregistrer le repas" saving={saving} onSubmit={save} />
          <button className="button ghost full" onClick={restart}>
            Recommencer avec une autre photo
          </button>
          <p className="hint center">Modèle utilisé : {result.model}</p>
        </>
      )}
    </div>
  );
}
