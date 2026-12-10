# VeriClaim Hackathon

> **Equipe Super-i** - solution livree pour le HackShield Graduate Hackathon 2026 (track Data & AI).
>
> Installation et lancement: voir [SOLUTION.md](SOLUTION.md).
> Rapport: source LaTeX [docs/rapport/rapport.tex](docs/rapport/rapport.tex), compilation en une commande (section Rapport ci-dessous). Le PDF n'est pas versionne: il porte les adresses des membres.
> Resultats mesures: [results/metrics.md](results/metrics.md), tableau de bord: [results/dashboard.html](results/dashboard.html).
>
> Branche: `BRANCH_Super-i` (format demande par l'organisateur: BRANCH_SQUAD Nom, avec le nom d'equipe Super-i). Les fichiers du kit de depart sont conserves tels quels;
> les ajouts sont decrits dans [SOLUTION.md](SOLUTION.md).


VeriClaim est un prototype de tri et d'arbitrage de sinistres d'assurance. Le systeme recoit un dossier de sinistre automobile et produit une decision traceable, un score de risque de fraude et un projet de lettre.

Ce depot est le kit de depart des equipes. Il contient le sujet, le perimetre recommande, les contrats d'echange, un dossier de demonstration et la grille d'evaluation.

## Demarrage rapide

1. Lire [BRIEF.md](BRIEF.md), puis choisir un niveau d'ambition.
2. Prendre connaissance du contrat [contracts/evidence-store.schema.json](contracts/evidence-store.schema.json).
3. Executer la chaine sur [data/sample-claim](data/sample-claim/).
4. Mesurer le resultat avec [EVALUATION.md](EVALUATION.md).
5. Pour noter les equipes, suivre [EVALUATOR_GUIDE.md](EVALUATOR_GUIDE.md).
6. Completer [SUBMISSION.md](SUBMISSION.md) avant la soutenance.
7. Pour le workflow des branches et les acces directs, suivre [COLLABORATION.md](COLLABORATION.md).
8. Pour les resultats et metriques a fournir, suivre [RESULTS_EXPECTATIONS.md](RESULTS_EXPECTATIONS.md).

## Travail demande aux equipes

Construire un prototype qui transforme un dossier de sinistre automobile en decision exploitable et verifiable.

Le prototype doit au minimum :

- recevoir et valider un dossier de sinistre ;
- analyser au moins deux modalites, par exemple formulaire + image ou formulaire + document ;
- produire des conclusions structurees dans l'EvidenceStore ;
- rechercher les clauses pertinentes du contrat et citer les preuves utilisees ;
- calculer un score de risque de fraude avec des signaux explicables ;
- prendre une decision ou orienter le dossier vers une revue humaine ;
- gerer au moins un fichier manquant, une information contradictoire ou une sortie invalide ;
- fournir une demonstration, des tests et des mesures ;
- documenter les choix techniques, les limites, la latence et le cout estime.

Les equipes peuvent choisir le niveau de base, intermediaire ou avance decrit dans [BRIEF.md](BRIEF.md). Elles doivent privilegier une chaine complete et mesuree plutot qu'une couverture superficielle de toutes les modalites.

## Dataset principal recommande

Le projet recommande **VehiDE** pour l'analyse des dommages automobiles. Il contient environ 13 945 photos haute resolution et plus de 32 000 instances annotees. La page du dataset indique une licence Apache 2.0. Les instructions de telechargement reproductibles sont dans [data/vehide/README.md](data/vehide/README.md).

Les images ne sont pas incluses dans GitHub en raison de leur taille ; chaque equipe les telecharge localement.

Le pack de cas synthetiques inclut aussi des declarations, polices, clauses de contrat et resultats attendus pour tester le flux complet : [data/synthetic-dataset/README.md](data/synthetic-dataset/README.md).



## Principes non negociables

- Les donnees de demonstration sont synthetiques : ne jamais deposer de donnees personnelles reelles.
- L'arbitre ne lit que l'EvidenceStore, jamais les pieces brutes.
- Toute affirmation de decision doit citer un `evidence_id` existant.
- Une sortie invalide doit etre rejetee explicitement et rester observable.
- Les secrets restent dans un fichier `.env` local et ne sont jamais commites.

## Structure

```text
BRIEF.md                 Sujet et objectifs
ARCHITECTURE.md          Architecture cible et flux de demo
DATASETS.md              Donnees autorisees et regles de confidentialite
EVALUATION.md            Mesures et grille de notation
SUBMISSION.md            Checklist de rendu des equipes
EVALUATOR_GUIDE.md       Procedure de notation commune
contracts/               Contrats JSON de l'interface entre agents
data/sample-claim/       Dossier synthetique de demonstration
data/synthetic-dataset/  Cas, polices et contrat synthetiques
data/vehide/             Instructions pour le dataset image principal
```

## Services optionnels

Une implementation locale est acceptable. Les services suivants sont facultatifs : un fournisseur LLM, Supabase pour la persistance et Langfuse pour la tracabilite. Les equipes doivent documenter leurs choix et les limites de leur prototype.

## Detecteur d'images optionnel

L'agent image livre par defaut est une segmentation couleur: elle lit les illustrations
du jeu synthetique, pas une photo quelconque. Un second backend, eteint par defaut, s'appuie
sur un detecteur pre-entraine public (`vineetsarpal/yolov11n-car-damage`, poids Apache 2.0
non commites, 14 classes de dommages).

```bash
pip install ultralytics                 # dependance optionnelle, AGPL-3.0
python3 scripts/fetch_detector.py       # ecrit models/yolov11n-car-damage.pt
export VERICLAIM_DETECTOR=1
python3 scripts/evaluate_vision.py      # mesure sur photos reelles annotees
```

Ce backend est un signal d'appui, jamais une decision: il ajoute une preuve
`ev-image-<n>-detector` et, en cas de desaccord avec la segmentation, un drapeau qui route
le dossier vers la revue humaine. Mesure du 10 decembre sur 18 photos reelles annotees a la
main: precision 0,67, rappel 0,67, taux de faux positifs 0,17 sur les voitures saines,
190 ms par image sur un coeur. Sur les 54 dossiers evalues, detecteur allume ou eteint donne
les memes decisions. Un faux positif a 0,81 sur une voiture impeccable figure dans le rapport,
section 10.6.

## Rapport

Le rapport est ecrit en LaTeX et se compile en une commande, a partir des chiffres de `results/metrics.json`:

    cd docs/rapport
    tectonic -X compile rapport.tex

`tectonic` se telecharge seul, sans installation de TeX Live complete. Sur une machine
equipee, `pdflatex rapport.tex` fonctionne aussi si `booktabs`, `listings`, `caption`,
`fancyhdr` et `fontspec`/`tex-gyre` sont installes (sinon: `lualatex`).

Les adresses des membres ne sont pas dans le depot: elles vivent dans `docs/rapport/equipe.tex`,
non versionne, ecrit par `scripts/make_report_tex.py` a partir de `vericlaim-team.json`. Sans ce
fichier, la page de titre affiche `a completer` et le reste du document compile normalement.

## Licence des donnees

Chaque equipe doit verifier la licence des jeux de donnees externes utilises et l'indiquer dans sa presentation. Le dossier `data/sample-claim` est synthetique et fourni uniquement pour la demonstration.