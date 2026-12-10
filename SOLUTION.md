# Solution VeriClaim, equipe Super-i

HackShield Graduate Hackathon 2026, track Data & AI. Prototype de tri et
d'arbitrage de sinistres automobiles, construit sur le depot de depart
`HackShield-Graduate-Hackathon-2026-Data-AI-Challenge`.

Le rapport PDF demande par l'organisateur est dans `docs/RAPPORT_HackShield_Super-i.pdf`.

## Ce que fait le prototype

Un dossier de sinistre automobile entre (formulaire, images de dommage, devis
de reparation). Le systeme produit une decision traceable, un score de risque
de fraude, un projet de lettre et, pour chaque affirmation, les identifiants
des preuves utilisees.

La chaine est **entierement deterministe**. Aucun appel a un fournisseur de
modele de langage, aucune cle API, aucun telechargement de modele. Les seules
dependances sont la bibliotheque standard de Python 3.10 et, pour les images
raster, Pillow. Consequence directe: une decision est reproductible au bit
pres, et le meme dossier donne toujours la meme sortie.

## Installation

```bash
python3 --version           # 3.10 ou plus recent
python3 -m pip install -r requirements.txt   # optionnel (Pillow, pypdf)
```

`requirements.txt` est vide par defaut: le coeur du prototype tourne sans
installation. Pillow n'est necessaire que pour les images raster (PNG, JPEG);
pypdf ou `pdftotext` seulement pour les devis au format PDF.

## Lancement

```bash
# les quatre dossiers officiels
python3 -m vericlaim.cli run-all --out results/official

# un dossier, avec la lettre generee
python3 -m vericlaim.cli run --claim CLM-SYN-003 --letter

# un dossier autonome (data/sample-claim)
python3 -m vericlaim.cli run-folder data/sample-claim

# dossier en attente de revue humaine
python3 -m vericlaim.cli review --out results/official

# Interface Web HTML locale (bibliotheque standard uniquement)
python3 vericlaim-ui/server.py --port 8000
# ouvrir http://127.0.0.1:8000

# API locale minimale (bibliotheque standard)
python3 -m vericlaim.cli serve --port 8000

# Service HTTP FastAPI (optionnel): les sept routes de l'enonce
pip install -r requirements-api.txt
python3 -m vericlaim.service --port 8000
# documentation interactive: http://127.0.0.1:8000/docs
```

Les sept routes du service:

| methode | route | role |
| --- | --- | --- |
| POST | `/claims` | creer un dossier (police, incident, montant) |
| POST | `/claims/{id}/documents` | deposer une ou plusieurs pieces (multipart) |
| POST | `/claims/{id}/analyze` | lancer la chaine complete |
| GET | `/claims/{id}` | etat du dossier |
| GET | `/claims/{id}/evidence` | EvidenceStore complet |
| GET | `/claims/{id}/decision` | decision machine, revue humaine, lettre |
| POST | `/claims/{id}/review` | enregistrer la revue humaine |

Le service est une enveloppe: il ne decide rien. Il depose les pieces, appelle
`vericlaim.orchestrator.run` et rend le resultat. Un test compare la decision
rendue par HTTP a celle du coeur appele directement: elles sont identiques
(`tests/test_service.py::test_decision_identiques_au_coeur`). Une revue humaine
en desaccord (`verdict: override`) remplace la decision finale et conserve la
decision machine pour l'audit.

Evaluation complete (jeu officiel, 50 dossiers generes, perturbations,
ablations, stabilite, figures, tableau de bord):

```bash
python3 scripts/generate_cases.py
python3 scripts/evaluate.py
python3 scripts/make_report.py
```

Tests:

```bash
python3 -m unittest discover -s tests -v
```

## Chaine de traitement

```
dossier entrant
      |
validation et ingestion ............ invalid_input
      |
specialistes (formulaire, document, image) .... low_quality, extraction_failed
      |
EvidenceStore (contrat contracts/evidence-store.schema.json)
      |
auditeur de coherence .............. ambigu / incoherent
      |
raisonneur de contrat (BM25 + regles de garantie)
      |
agregateur de fraude (signaux ponderes)
      |
arbitre aveugle (ne lit que le store) .......... citation_invalid
      |
decision + lettre de sortie
```

Le coordinateur est du code: l'ordre des etapes, les reprises et les etats
d'erreur sont fixes. Un specialiste qui echoue n'interrompt pas la chaine, son
erreur est enregistree et l'arbitre voit la lacune.

## Organisation du code

| chemin | role |
| --- | --- |
| `vericlaim/ingest.py` | reception, validation, classification du type de sinistre |
| `vericlaim/agents/form_agent.py` | preuves du formulaire et conditions de la police |
| `vericlaim/agents/document_agent.py` | extraction des devis (montant, date, zone, reference) |
| `vericlaim/agents/image_agent.py` | analyse des images: segmentation, gravite, vue |
| `vericlaim/checks.py` | controles de coherence partages |
| `vericlaim/consistency.py` | statut de coherence du dossier |
| `vericlaim/contract.py` | clauses, BM25, matrice de garantie |
| `vericlaim/fraud.py` | score de fraude et signaux |
| `vericlaim/arbiter.py` | decision, citations, validations |
| `vericlaim/letter.py` | projet de lettre |
| `vericlaim/orchestrator.py` | chaine, etats d'erreur, mesures |
| `vericlaim/schema.py` | validation du contrat EvidenceStore |
| `vericlaim/cli.py`, `vericlaim/api.py` | ligne de commande, API locale minimale |
| `vericlaim/service/` | service HTTP FastAPI optionnel (sept routes), enveloppe du coeur |
| `vericlaim/agents/detector_agent.py` | detecteur pre-entraine optionnel, signal d'appui seulement |
| `scripts/generate_cases.py` | jeu de 50 dossiers synthetiques avec etiquettes |
| `scripts/evaluate.py` | mesures, perturbations, ablations, figures, tableau de bord |
| `scripts/compare.py` | comparaison avec une chaine naive et cas economique |
| `scripts/make_demo.py` | video de demonstration a partir d'une execution reelle |
| `scripts/make_report.py` | rapport PDF a partir des mesures |
| `vericlaim/naive.py` | chaine naive de reference, pour la comparaison |

## Resultats

Voir `results/metrics.md`, `results/metrics.json`, `results/comparison.md` et
`results/dashboard.html`. Les chiffres sont regeneres par `scripts/evaluate.py`
et `scripts/compare.py`; le rapport PDF et la video sont produits a partir de
ces fichiers.

Demonstration video (59 s): `docs/DEMO_vericlaim.mp4`, generee par
`scripts/make_demo.py`. Elle n'affiche que des lignes capturees lors d'une
execution reelle.

Chaine de regeneration complete:

```bash
python3 scripts/generate_cases.py
python3 scripts/evaluate.py
python3 scripts/compare.py
python3 scripts/make_demo.py      # necessite ffmpeg
python3 scripts/make_report.py
```

## Limites assumees

- L'analyse d'image par defaut est une segmentation couleur. Elle fonctionne sur
  les illustrations du jeu synthetique et sur des dommages marques, pas sur une
  photo reelle quelconque. Aucun modele n'a ete entraine sur VehiDE: le jeu n'est
  distribue que sur Kaggle, et l'API repond 404 sans identifiants.
- Un detecteur pre-entraine public est livre en option, eteint par defaut
  (`vericlaim/agents/detector_agent.py`, poids non commites). Mesure sur 18 photos
  reelles annotees a la main: precision 0,67, rappel 0,67, faux positifs 0,17 sur
  les voitures saines, 190 ms par image. Il ajoute une preuve et peut router en
  revue humaine, jamais approuver seul. La bibliotheque qui l'execute (ultralytics)
  est en AGPL-3.0, d'ou la dependance optionnelle.
- Les etiquettes du jeu genere viennent du meme cahier des charges que le
  prototype: les scores eleves mesurent une conformite aux regles, pas une
  exactitude metier sur des dossiers reels.
- La modalite audio n'est pas traitee.
- Le score de fraude n'est calcule que si le dossier entre dans le perimetre
  d'une indemnisation; un refus pour exclusion n'est pas note, ses anomalies
  restent consignees.
