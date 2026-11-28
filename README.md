# Nutrivue : journal alimentaire IA, prototype fonctionnel (SEG 4505)

Application web mobile : on photographie un repas, une IA de vision reconnaît les ingrédients visibles et estime leurs portions, puis les valeurs nutritionnelles sont calculées à partir de **USDA FoodData Central**. On corrige au besoin, on enregistre, et on suit sa journée par rapport à ses objectifs.

> Preuve de concept pour le cours SEG 4505, pas un produit prêt pour la production. Les ingrédients et les portions sont des **estimations d'IA**. La précision de ce prototype **n'a pas été mesurée**. L'objectif du produit final (erreur relative moyenne ≤ 20 % sur les calories, inspirée des tolérances d'étiquetage de l'ACIA) est une cible, pas un résultat démontré.

## Ce qui est implémenté

| Exigence | Où |
|---|---|
| FR1 Photo (appareil photo ou fichier), aperçu, analyse, chargement, erreurs | `frontend/src/pages/Scan.tsx`, `backend/app/analysis.py` |
| FR2 Ingrédients : nom, grammes, calories, protéines, glucides, lipides, mention « estimation IA » | `components/MealEditor.tsx`, `backend/app/ai.py` |
| FR3 Calcul USDA proportionnel au poids, totaux, cache, aucune valeur inventée | `backend/app/usda.py`, `backend/app/nutrition.py` |
| FR4 Modifier les grammes, retirer, ajouter un ingrédient, recalcul automatique | `components/MealEditor.tsx`, `components/FoodSearch.tsx` |
| FR5 Journal : enregistrer, catégories, photo, consulter, modifier, supprimer, naviguer par date, visiteurs isolés sans compte | `backend/app/journal.py`, `pages/Journal.tsx`, `pages/MealPage.tsx` |
| FR6 Tableau de bord : calories consommées, objectif, reste, macros, barres de progression, repas du jour | `pages/Home.tsx` |
| FR7 Objectifs personnels modifiables (valeurs de démonstration par défaut) | `pages/Profile.tsx` |
| Limites d'usage : 5 analyses par visiteur et par jour, limite par IP, limite globale, limite de requêtes par minute, taille d'image | `backend/app/limits.py`, `backend/app/main.py` |
| RFB n° 4 et 5 : consigne à l'IA d'estimer le poids par surface visible → volume → densité, et de supposer les plats mélangés (soupes) uniformes jusqu'au fond | `backend/app/ai.py` (`PROMPT`) |
| RFB n° 10 : application installable sur l'écran d'accueil (Android et iOS), avec manifeste, icônes et service worker sans cache | `frontend/public/`, `frontend/build.mjs` |
| Premier essai de précision sur des repas pesés (rapport des écarts de calories) | `backend/scripts/precision_test.py`, `samples/README.md` |

**Hors périmètre (prévu pour le produit final, non implémenté) :** comptes utilisateurs, entraînement ou entraînement incrémental d'un modèle d'IA, étalonnage automatique de l'échelle, infrastructure AWS de production, applications natives Android/iOS.

## Architecture

```
Navigateur (téléphone ou ordinateur)
   │  React + TypeScript, hébergé sur Vercel
   ▼
API Python (Starlette + Uvicorn), hébergée sur Render
   ├── IA de vision existante (Google Gemini par défaut ; OpenAI ou Anthropic en option)
   │     → noms des ingrédients visibles + grammes estimés (jamais de valeurs nutritionnelles)
   ├── USDA FoodData Central → valeurs pour 100 g → calcul proportionnel au poids
   └── PostgreSQL (Neon) → journal, objectifs, photos compressées, cache USDA, compteurs d'usage
```

Choix techniques :
- **Backend Starlette** : c'est le cadre ASGI sur lequel FastAPI est construit (mêmes performances, serveur Uvicorn identique), avec moins de dépendances. Le code est séparé en couches : `main.py` (HTTP), `analysis.py` et `journal.py` (logique), `usda.py` et `ai.py` (services externes), `db.py` (données).
- **Base de données** : PostgreSQL (Neon) en production ; SQLite automatiquement en local si `DATABASE_URL` est vide. Les mêmes requêtes SQL servent aux deux.
- **Photos** : compressées dans le navigateur (≈ 1280 px), revalidées et réduites sur le serveur (1024 px pour l'IA, 640 px stockées dans la base). Le disque de Render n'est pas utilisé, car il est effacé à chaque redémarrage.
- **Frontend** : React + TypeScript, regroupé par esbuild (un seul petit script `build.mjs`, sans configuration complexe). Navigation par onglets en bas, routes par `#`.

## Structure

```
backend/
  app/            code de l'API
  tests/          tests pytest (calculs, USDA, IA, journal, limites)
  requirements.txt, .env.example, .python-version
frontend/
  src/            application React (pages/, components/)
  build.mjs       construction (esbuild)
  index.html, package.json, vercel.json, .env.example
docs/LIMITATIONS_AND_COSTS.md   limites connues et coûts d'hébergement
samples/          photos de repas pour la démonstration
render.yaml       déploiement Render (Blueprint)
```

## Lancer en local (Windows, PowerShell)

Prérequis : Python 3.12+ et Node.js 20+.

```powershell
# 1. API
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env        # puis renseigner GEMINI_API_KEY (et USDA_API_KEY)
uvicorn app.main:app --reload # http://localhost:8000/api/health

# 2. Interface (dans un 2e terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

Variante à un seul serveur : `npm run build` dans `frontend/`, puis l'API sert aussi l'interface sur http://localhost:8000.

Sur macOS/Linux : `source .venv/bin/activate` et `cp .env.example .env`.

## Tests

```powershell
cd backend
pytest
```

50 tests couvrent : le calcul proportionnel et les totaux, l'absence de valeurs inventées, la lecture des réponses USDA (kcal, kJ ignorés, énergie Atwater des aliments « Foundation »), le choix de la meilleure correspondance (p. ex. riz **cuit** plutôt que cru), le cache USDA, la validation des réponses de l'IA et le repli vers un 2e modèle, les quotas (visiteur, IP, global, code d'équipe, remboursement si l'IA échoue), le refus des images invalides ou trop lourdes, et le journal (création, modification avec recalcul côté serveur, suppression, isolation entre visiteurs, objectifs).

Ils couvrent aussi les calculs de l'outil de précision.

Les services externes sont remplacés dans les tests par un petit serveur local qui répond au format documenté. L'application, elle, appelle toujours les vrais services.

## Déploiement (tout gratuit)

L'ordre compte : base de données → clés → API → interface → autorisation CORS.

1. **Neon (PostgreSQL)** : créer un compte sur neon.com, puis un projet, dans la région **AWS US East 2 (Ohio)**, la même que le serveur Render (`region: ohio` dans `render.yaml`). Copier la *connection string* (version « pooled »), qui commence par `postgresql://`.
2. **Clé Gemini** : sur https://aistudio.google.com, cliquer sur *Get API key*. Dans AI Studio, vérifier quels modèles sont disponibles gratuitement pour la clé et ajuster `GEMINI_MODELS` si besoin.
3. **Clé USDA** : https://fdc.nal.usda.gov/api-key-signup (gratuit, reçue par courriel). `DEMO_KEY` est trop limité pour une démonstration.
4. **GitHub** : pousser ce dépôt.
5. **Render (API)** : *New > Blueprint*, choisir le dépôt (`render.yaml` est détecté, région Ohio). Renseigner `DATABASE_URL`, `GEMINI_API_KEY`, `USDA_API_KEY`, `DEMO_ACCESS_CODE` (facultatif) et, pour l'instant, `ALLOWED_ORIGINS=http://localhost:5173`. Une fois le déploiement terminé, vérifier `https://<service>.onrender.com/api/health` : il doit afficher `"database": "ok"` et `"ai_configured": true`.
6. **Vercel (interface)** : *Add New > Project*, choisir le dépôt, **Root Directory = `frontend`**. Ajouter la variable `API_URL=https://<service>.onrender.com` (sans `/` final), puis déployer.
7. **CORS** : dans Render, mettre `ALLOWED_ORIGINS=https://<projet>.vercel.app` (l'URL exacte donnée par Vercel), enregistrer et redéployer.
8. **Test final** : ouvrir l'URL Vercel sur un téléphone, analyser une vraie photo, corriger une portion, enregistrer, puis vérifier le tableau de bord. `/api/health` ne contacte pas le modèle d'IA : seule une vraie analyse confirme que la clé Gemini et le modèle choisi fonctionnent.
9. **Installer l'application sur un téléphone** : sur Android (Chrome), menu ⋮ puis *Installer l'application* ou *Ajouter à l'écran d'accueil* ; sur iPhone (Safari), bouton Partager puis *Sur l'écran d'accueil*.
10. **Téléphone de démonstration** : dans *Profil > Accès équipe*, entrer le `DEMO_ACCESS_CODE`. En classe, tout le monde partage la même adresse IP, et sa limite quotidienne pourrait autrement être atteinte.

## Variables d'environnement

Backend : voir `backend/.env.example` (chaque variable y est commentée). Frontend : `API_URL` (URL de l'API Render) et `APP_NAME` (nom affiché), à définir dans Vercel.

## Limites et coûts

Voir [docs/LIMITATIONS_AND_COSTS.md](docs/LIMITATIONS_AND_COSTS.md).
