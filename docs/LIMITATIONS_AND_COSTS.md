# Limites connues et coûts d'hébergement

## Limites du prototype

**Estimations**
- Les ingrédients et les grammes sont estimés par un modèle de vision généraliste à partir d'une seule photo. Il n'y a ni étalonnage de l'échelle ni mesure de profondeur : une grande assiette prise de près peut être sous-estimée, et inversement.
- Les ingrédients invisibles (huile, sel, sauce cachée, garniture intérieure) ne sont pas détectés.
- Une correspondance USDA peut être imparfaite (p. ex. une préparation maison comparée à un aliment générique). L'utilisateur voit l'aliment USDA retenu et peut le changer.
- Quand aucun aliment USDA ne correspond, les valeurs ne sont **pas** calculées (rien n'est inventé) et le total est indiqué comme partiel.
- La précision de bout en bout **n'a pas été mesurée**. La cible du produit final (erreur relative moyenne ≤ 20 % sur les calories) devra être validée par des tests sur des repas pesés.

**Fonctionnement**
- Il n'y a pas de compte : le journal est lié à un identifiant anonyme stocké dans le navigateur. Effacer les données du site ou changer d'appareil donne un journal vide.
- Les quotas reposent sur l'identifiant du visiteur et sur l'adresse IP (lue dans les en-têtes du proxy de l'hébergeur). Ils limitent les abus courants, sans être infaillibles. La limite globale quotidienne reste la protection principale contre les coûts.
- Plusieurs personnes sur le même réseau (une salle de classe) partagent une adresse IP, donc sa limite quotidienne. L'équipe utilise le code `DEMO_ACCESS_CODE` pendant la démonstration.
- L'identifiant anonyme du visiteur est la seule clé de son journal. Il figure dans l'adresse des photos et peut donc apparaître dans les journaux du serveur. C'est acceptable pour un prototype sans données sensibles, mais un vrai produit utiliserait des comptes et des jetons d'accès.
- Les journées des quotas sont comptées en UTC (remise à zéro à 19 h, heure d'Ottawa, en hiver).
- La limite de requêtes par minute est gardée en mémoire : elle repart à zéro à chaque redémarrage et suppose une seule instance du serveur.
- Les photos non enregistrées dans un repas sont supprimées après 24 h.
- La base USDA est en anglais : la recherche manuelle se fait en anglais (p. ex. « rice cooked »).

**Hébergement gratuit**
- Render (gratuit) met l'API en veille après environ 15 minutes d'inactivité. La première requête suivante peut prendre de 30 à 60 secondes ; l'interface affiche alors un message de démarrage.
- **Avant la présentation**, ouvrir l'application quelques minutes à l'avance pour réveiller le serveur.

## Coûts mensuels estimés

Budget visé : **0 $ par mois**, dans les quotas gratuits. C'est une cible, pas une garantie de disponibilité ou d'usage illimité. Vérifier les prix et les quotas en vigueur avant le déploiement et pendant toute la période d'évaluation.

| Service | Rôle | Coût estimé |
|---|---|---|
| Vercel | Hébergement de l'interface + URL publique `*.vercel.app` | 0 $ (offre gratuite) |
| Render | Hébergement de l'API | 0 $ (offre gratuite, avec mise en veille) |
| Neon | Base PostgreSQL persistante | 0 $ dans les limites gratuites |
| Google Gemini API | Reconnaissance des ingrédients | 0 $ avec un modèle et un quota gratuits admissibles |
| USDA FoodData Central | Données nutritionnelles | 0 $ (environ 1 000 requêtes par heure par clé) |
| GitHub | Code source | 0 $ |

**Option payante (non activée) :** une instance Render payante (environ 7 $ US par mois, prix à vérifier) éviterait la mise en veille. Aucun service payant ne doit être activé sans approbation.

## Protections contre les coûts

| Protection | Réglage | Valeur par défaut |
|---|---|---|
| Analyses par visiteur et par jour | `ANALYSIS_LIMIT_PER_VISITOR` | 5 |
| Analyses par adresse IP et par jour | `ANALYSIS_LIMIT_PER_IP` | 20 |
| Analyses pour tout le serveur, par jour | `ANALYSIS_LIMIT_GLOBAL` | 100 |
| Requêtes par minute et par IP | `REQUESTS_PER_MINUTE_PER_IP` | 120 |
| Taille maximale d'une image envoyée | `MAX_UPLOAD_MB` | 8 Mo |
| Arrêt complet de l'IA (le journal reste utilisable) | `AI_ENABLED=false` | activée |
| Code d'équipe (ignore les limites par visiteur et par IP, pas la limite globale) | `DEMO_ACCESS_CODE` | vide (désactivé) |

Autres mesures :
- Une analyse dont l'appel à l'IA échoue n'est pas décomptée.
- Les images invalides sont refusées avant tout appel à l'IA.
- Les recherches USDA sont mises en cache dans la base et en mémoire.
- Les images sont compressées avant l'analyse (≈ 150 à 400 Ko au lieu de plusieurs Mo).
- Quand un quota est atteint, un message clair s'affiche et le journal reste utilisable.
- Si le quota d'un modèle Gemini est épuisé, l'API essaie le modèle suivant de `GEMINI_MODELS`. Si tous sont épuisés, elle renvoie un message d'attente : jamais de bascule vers un service payant.

**Stockage Neon :** une photo stockée pèse environ 40 à 80 Ko. Environ 1 000 repas avec photo occupent donc moins de 100 Mo.
