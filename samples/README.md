# Photos de démonstration et premier essai de précision

## Photos de démonstration

Placez ici 3 ou 4 **vraies photos de repas** (JPEG) pour la démonstration, par exemple :

- une assiette avec 3 ou 4 aliments bien séparés (le cas idéal) ;
- une salade composée, pour montrer la séparation des ingrédients (laitue, tomate, carotte…) ;
- une **soupe** avec des morceaux visibles, pour montrer l'exigence 4 du RFB (ce qui est visible en surface est supposé uniforme jusqu'au fond) ;
- un plat difficile (pâtes en sauce), pour montrer la correction manuelle et les limites.

Conseils de prise de vue : l'assiette entière, prise par le dessus ou légèrement en angle, une bonne lumière, et pas d'objets superflus.

Les photos doivent être de vrais repas photographiés par l'équipe : aucune photo générée ou simulée.

## Premier essai de précision (`precision/`)

L'objectif est de comparer l'estimation de l'application à des repas **pesés**. On le présente honnêtement : c'est un premier essai sur quelques repas, **pas** une mesure de précision du système.

### Protocole (environ 10 minutes par repas)

1. **Peser chaque ingrédient séparément**, tel qu'il sera mangé (cuit si c'est cuit), sur une balance de cuisine, en remettant la balance à zéro avec le contenant (fonction tare).
2. Dresser l'assiette, puis **prendre la photo** comme dans l'application : assiette entière, par le dessus.
3. Copier la photo dans `samples/precision/` (p. ex. `repas1.jpg`).
4. Noter une ligne par ingrédient dans `samples/precision/repas.csv` (copier `repas.exemple.csv`) :
   - `photo` : nom du fichier photo ;
   - `ingredient` : nom en français ;
   - `usda` : terme de recherche USDA en anglais, comme dans l'application (p. ex. `rice white cooked`) ;
   - `grammes` : poids pesé.
5. Pour une soupe, peser séparément le bouillon et les morceaux si possible. Sinon, noter le poids total avec un terme USDA de soupe.

Visez 5 à 10 repas variés, dont une soupe et un plat mélangé. Le fichier peut être édité dans Excel ; les séparateurs `,` et `;` sont acceptés.

### Lancer l'essai

Avec le serveur démarré (terminal 1) et `DEMO_ACCESS_CODE` défini dans `backend/.env` pour ne pas être bloqué par la limite d'analyses :

```powershell
cd backend
.venv\Scripts\Activate.ps1
python scripts\precision_test.py
```

Le script analyse chaque photo comme l'application et calcule les calories « de référence » à partir des poids pesés et des valeurs USDA. Il écrit ensuite `samples/precision/resultats.md` : écart de calories par repas, écart moyen, nombre de repas à ±20 %, et détail des ingrédients. Chaque repas utilise une analyse d'IA.

Pour tester la version en ligne : `python scripts\precision_test.py --api https://<service>.onrender.com`.
