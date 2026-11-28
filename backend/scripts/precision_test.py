"""First precision test on real meals weighed by the team.

For each photographed meal, the team weighs every ingredient and writes one
line per ingredient in a CSV file (see samples/precision/repas.exemple.csv):

    photo,ingredient,usda,grammes
    repas1.jpg,Riz blanc,rice white cooked,152

The script then, for each meal:
1. sends the photo to the running API (/api/analyze), like the app does;
2. computes the "reference" calories from the weighed grams and the USDA
   values of the foods chosen by the team (/api/foods/search);
3. compares the two and writes a report (samples/precision/resultats.md).

This is a first trial on a handful of meals, not a statistically valid
accuracy measurement. The report says so.

Usage (from the backend/ folder, with the server running):
    python scripts/precision_test.py
    python scripts/precision_test.py --api https://your-api.onrender.com
The DEMO_ACCESS_CODE from backend/.env is sent automatically, so the per-visitor
daily quota does not stop the test.
"""

from __future__ import annotations

import argparse
import csv
import io
import statistics
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import requests
from PIL import Image, ImageOps

BACKEND = Path(__file__).resolve().parent.parent
DEFAULT_DIR = BACKEND.parent / "samples" / "precision"
TARGET = 0.20  # project target for the final product (not a prototype claim)


@dataclass
class RealIngredient:
    name: str
    usda: str
    grams: float
    kcal: float | None = None
    usda_description: str | None = None


@dataclass
class MealResult:
    photo: str
    real: list[RealIngredient] = field(default_factory=list)
    ai_items: list[dict] = field(default_factory=list)
    ai_kcal: float | None = None
    ai_unmatched: int = 0
    error: str | None = None

    @property
    def real_kcal(self) -> float | None:
        if any(i.kcal is None for i in self.real):
            return None
        return round(sum(i.kcal for i in self.real), 1)  # type: ignore[misc]

    @property
    def real_grams(self) -> float:
        return round(sum(i.grams for i in self.real), 1)

    @property
    def ai_grams(self) -> float:
        return round(sum(float(i.get("grams") or 0) for i in self.ai_items), 1)

    @property
    def kcal_error(self) -> float | None:
        """Signed relative calorie error: +0.15 means the AI overestimated by 15 %."""
        if self.ai_kcal is None or not self.real_kcal:
            return None
        return (self.ai_kcal - self.real_kcal) / self.real_kcal

    @property
    def grams_error(self) -> float | None:
        if not self.ai_items or not self.real_grams:
            return None
        return (self.ai_grams - self.real_grams) / self.real_grams


def summarize(results: list[MealResult]) -> dict:
    errors = [abs(r.kcal_error) for r in results if r.kcal_error is not None]
    grams = [abs(r.grams_error) for r in results if r.grams_error is not None]
    return {
        "meals": len(results),
        "compared": len(errors),
        "mean_abs_kcal_error": statistics.mean(errors) if errors else None,
        "median_abs_kcal_error": statistics.median(errors) if errors else None,
        "within_target": sum(1 for e in errors if e <= TARGET),
        "mean_abs_grams_error": statistics.mean(grams) if grams else None,
    }


def read_csv(path: Path) -> dict[str, list[RealIngredient]]:
    meals: dict[str, list[RealIngredient]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        sample = handle.read(2048)
        handle.seek(0)
        try:
            dialect: type[csv.Dialect] | csv.Dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        except csv.Error:
            dialect = csv.excel
        for line, row in enumerate(csv.DictReader(handle, dialect=dialect), start=2):
            try:
                photo = row["photo"].strip()
                grams = float(row["grammes"].replace(",", "."))
                ingredient = RealIngredient(row["ingredient"].strip(), row["usda"].strip(), grams)
            except (KeyError, ValueError, AttributeError) as exc:
                sys.exit(f"Ligne {line} invalide dans {path.name} : {exc}. Colonnes attendues : photo,ingredient,usda,grammes")
            if photo:
                meals.setdefault(photo, []).append(ingredient)
    return meals


def compressed(photo: Path) -> bytes:
    """Same compression as the app (longest side 1280 px, JPEG)."""
    with Image.open(photo) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((1280, 1280))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=85)
        return buffer.getvalue()


def demo_code() -> str:
    sys.path.insert(0, str(BACKEND))
    from app.config import settings  # reads backend/.env

    return settings.demo_access_code


def run(api: str, folder: Path, csv_name: str) -> list[MealResult]:
    session = requests.Session()
    session.headers["X-Visitor-Id"] = str(uuid.uuid4())
    code = demo_code()
    if code:
        session.headers["X-Demo-Code"] = code
    else:
        print("Attention : DEMO_ACCESS_CODE est vide dans backend/.env, la limite d'analyses par visiteur s'applique.")

    results = []
    for photo, real in read_csv(folder / csv_name).items():
        result = MealResult(photo=photo, real=real)
        results.append(result)
        print(f"- {photo} : ", end="", flush=True)
        path = folder / photo
        if not path.is_file():
            result.error = "photo introuvable"
            print(result.error)
            continue
        for ingredient in real:
            response = session.get(f"{api}/api/foods/search", params={"q": ingredient.usda}, timeout=60)
            foods = response.json().get("foods", []) if response.ok else []
            if foods:
                food = foods[0]
                ingredient.usda_description = food["description"]
                ingredient.kcal = round(food["kcal"] * ingredient.grams / 100, 1)
        response = session.post(
            f"{api}/api/analyze", data=compressed(path), headers={"Content-Type": "image/jpeg"}, timeout=180
        )
        if not response.ok:
            result.error = response.json().get("error", f"HTTP {response.status_code}")
            print(f"erreur ({result.error})")
            continue
        data = response.json()
        result.ai_items = data["items"]
        result.ai_kcal = data["totals"]["kcal"]
        result.ai_unmatched = data["totals"]["unmatched_items"]
        error = result.kcal_error
        print(f"IA {result.ai_kcal} kcal, référence {result.real_kcal} kcal" + (f", écart {error:+.0%}" if error is not None else ""))
    return results


def pct(value: float | None, signed: bool = False) -> str:
    if value is None:
        return "—"
    return f"{value:+.0%}" if signed else f"{value:.0%}"


def report(results: list[MealResult], api: str) -> str:
    s = summarize(results)
    lines = [
        "# Premier essai de précision sur des repas pesés",
        "",
        f"Généré le {datetime.now():%Y-%m-%d %H:%M} avec l'API {api}.",
        "",
        "> **À lire avant de présenter ces chiffres.** Il s'agit d'un premier essai sur "
        f"{s['meals']} repas photographiés et pesés par l'équipe. L'échantillon est trop petit pour mesurer "
        "la précision du système : ces résultats ne sont **pas** une précision démontrée. Les calories de "
        "référence sont calculées à partir des poids pesés et des valeurs USDA des aliments choisis par "
        "l'équipe. L'objectif du produit final (erreur relative moyenne ≤ 20 % sur les calories) reste une cible.",
        "",
        "## Résumé",
        "",
        "| Indicateur | Valeur |",
        "|---|---|",
        f"| Repas comparés | {s['compared']} sur {s['meals']} |",
        f"| Écart moyen sur les calories (valeur absolue) | {pct(s['mean_abs_kcal_error'])} |",
        f"| Écart médian sur les calories | {pct(s['median_abs_kcal_error'])} |",
        f"| Repas à ±20 % ou moins | {s['within_target']} sur {s['compared']} |",
        f"| Écart moyen sur le poids total | {pct(s['mean_abs_grams_error'])} |",
        "",
        "## Par repas",
        "",
        "| Photo | Calories IA | Calories référence | Écart | Poids IA | Poids pesé | Écart poids |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        if r.error:
            lines.append(f"| {r.photo} | erreur : {r.error} | | | | | |")
            continue
        lines.append(
            f"| {r.photo} | {r.ai_kcal} | {r.real_kcal if r.real_kcal is not None else '—'} | {pct(r.kcal_error, True)} "
            f"| {r.ai_grams} g | {r.real_grams} g | {pct(r.grams_error, True)} |"
        )
    lines += ["", "## Détail des ingrédients", ""]
    for r in results:
        if r.error:
            continue
        lines += [f"### {r.photo}", "", "| Pesé par l'équipe | g | kcal (USDA) | Estimé par l'IA | g | kcal |", "|---|---|---|---|---|---|"]
        for i in range(max(len(r.real), len(r.ai_items))):
            real = r.real[i] if i < len(r.real) else None
            ai = r.ai_items[i] if i < len(r.ai_items) else None
            lines.append(
                f"| {real.name if real else ''} | {real.grams if real else ''} | "
                f"{(real.kcal if real.kcal is not None else 'pas de correspondance USDA') if real else ''} | "
                f"{ai['name'] if ai else ''} | {ai['grams'] if ai else ''} | {ai['kcal'] if ai and ai['kcal'] is not None else ('—' if ai else '')} |"
            )
        if r.ai_unmatched:
            lines.append(f"\n{r.ai_unmatched} ingrédient(s) de l'IA sans correspondance USDA : total IA partiel.")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Premier essai de précision sur des repas pesés.")
    parser.add_argument("--api", default="http://localhost:8000", help="URL de l'API (par défaut : serveur local)")
    parser.add_argument("--folder", default=str(DEFAULT_DIR), help="Dossier contenant les photos et le CSV")
    parser.add_argument("--csv", default="repas.csv", help="Nom du fichier CSV dans le dossier")
    args = parser.parse_args()
    folder = Path(args.folder)
    if not (folder / args.csv).is_file():
        sys.exit(f"Fichier introuvable : {folder / args.csv}. Copiez repas.exemple.csv en {args.csv} et remplissez-le.")
    api = args.api.rstrip("/")
    print(f"Analyse des repas de {folder / args.csv} avec {api}")
    results = run(api, folder, args.csv)
    output = folder / "resultats.md"
    output.write_text(report(results, api), encoding="utf-8")
    s = summarize(results)
    print(f"\nÉcart moyen sur les calories : {pct(s['mean_abs_kcal_error'])} ({s['compared']} repas)")
    print(f"Rapport : {output}")


if __name__ == "__main__":
    main()
