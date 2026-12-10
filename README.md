<a id="readme-top"></a>

<div align="center">

[![Team](https://img.shields.io/badge/Squad-Super--i-0ea5e9?style=for-the-badge)](https://github.com/imad-elades/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge/tree/BRANCH_Super-i)
[![Branch](https://img.shields.io/badge/Branch-BRANCH__Super--i-22c55e?style=for-the-badge)](https://github.com/imad-elades/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge/tree/BRANCH_Super-i)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Deterministic](https://img.shields.io/badge/Pipeline-100%25%20Deterministic-a855f7?style=for-the-badge)](#architecture--workflow)
[![HackShield](https://img.shields.io/badge/HackShield-2026%20Data%20%26%20AI-ef4444?style=for-the-badge)](#about-the-project)

  <h1 align="center">VeriClaim — Équipe Super-i</h1>

  <p align="center">
    Prototype déterministe, explicable et traçable de tri et d'arbitrage de sinistres automobiles
    <br />
    <em>HackShield Graduate Hackathon 2026 — Track Data &amp; AI</em>
    <br />
    <a href="SOLUTION.md"><strong>Documentation technique »</strong></a>
    ·
    <a href="results/dashboard.html">Tableau de bord</a>
    ·
    <a href="docs/DEMO_vericlaim.mp4">Démo vidéo</a>
    ·
    <a href="docs/rapport/rapport.tex">Source du rapport LaTeX</a>
  </p>
</div>

<!-- TABLE OF CONTENTS -->
<details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#built-with">Built With</a></li>
        <li><a href="#principes-non-négociables">Principes non négociables</a></li>
      </ul>
    </li>
    <li><a href="#architecture--workflow">Architecture &amp; Workflow</a></li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li><a href="#usage">Usage</a></li>
    <li><a href="#résultats-sur-les-cas-synthétiques--évaluation">Résultats sur les cas synthétiques &amp; Évaluation</a></li>
    <li><a href="#jeux-de-données--détecteur-optionnel">Jeux de données &amp; Détecteur optionnel</a></li>
    <li><a href="#structure-du-dépôt--documentation-hackathon">Structure du dépôt &amp; Documentation Hackathon</a></li>
    <li><a href="#roadmap--limites-assumées">Roadmap &amp; Limites assumées</a></li>
    <li><a href="#rapport-pdf--conformité">Rapport PDF &amp; Conformité</a></li>
    <li><a href="#contact--équipe">Contact &amp; Équipe</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details>

---

<!-- ABOUT THE PROJECT -->
## About The Project

**VeriClaim** reçoit un dossier de sinistre automobile complet (formulaire de déclaration, police d'assurance, devis de réparation texte/PDF et photos/illustrations de dommages) et produit une **décision explicable et vérifiable**, un **score de risque de fraude** avec signaux détaillés, ainsi qu'un **projet de lettre** citant explicitement les identifiants de preuves utilisés.

Fonctionnalités clés livrées par l'équipe **Super-i** (sur la branche `BRANCH_Super-i` du fork du dépôt de départ) :

- **Validation & ingestion multimodale** (`vericlaim/ingest.py`) : contrôle des champs obligatoires, dates d'effet, garanties normalisées et pièces jointes (`form`, `document`/`pdf`, `image`, `contract`).
- **Spécialistes modulaires & contrat d'échange** (`contracts/evidence-store.schema.json`) : chaque agent produit des faits typés et horodatés dans un `EvidenceStore` validé à chaque exécution (`vericlaim/schema.py`).
- **Raisonnement contractuel & score de fraude** (`vericlaim/contract.py`, `vericlaim/fraud.py`) : recherche BM25 sur les clauses du contrat, matrice de garanties/exclusions et agrégation pondérée de signaux de fraude explicables.
- **Arbitre aveugle & garde-fous de citation** (`vericlaim/arbiter.py`) : l'arbitre ne lit jamais les pièces brutes ; toute affirmation doit citer un `evidence_id` existant. Une citation inventée ou non soutenue est rejetée et le dossier est routé en revue humaine (`human_review`).
- **Gestion des pannes & pièces manquantes** (`vericlaim/checks.py`, `vericlaim/consistency.py`, `vericlaim/orchestrator.py`) : un spécialiste en échec n'interrompt pas la chaîne ; les anomalies, contradictions et absences de pièces sont journalisées et orientent le dossier vers `human_review` ou `fraud_review`.

### Built With

- **Python 3.10+** (bibliothèque standard uniquement pour le cœur déterministe, la CLI, les tests unitaires et l'interface Web HTML)
- **Pillow (`PIL`) / `pypdf`** *(optionnels)* : lecture d'images raster (`PNG`/`JPEG`/`WEBP`) et extraction de devis PDF
- **FastAPI & Uvicorn** *(optionnels)* : service HTTP REST à 7 routes avec documentation interactive Swagger `/docs`
- **Ultralytics YOLOv11 (`vineetsarpal/yolov11n-car-damage`)** *(optionnel, désactivé par défaut)* : signal visuel complémentaire sur photos réelles
- **LaTeX (`tectonic`)** : génération automatisée du rapport à partir des métriques mesurées (`results/metrics.json`)

### Principes non négociables

- Les données du dépôt sont **100 % synthétiques** : aucune donnée personnelle réelle n'est présente.
- **L'arbitre ne lit que l'`EvidenceStore`**, jamais les pièces brutes (vérifié par le test `test_arbiter_runs_without_raw_files`).
- **Toute affirmation de décision cite un `evidence_id` existant** dans l'`EvidenceStore`.
- **Toute sortie invalide ou contradiction matérielle** est rejetée explicitement et reste observable.
- **Aucun secret ni clé API** dans le dépôt (`.env.example` est vide ; aucune clé n'est nécessaire).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Architecture & Workflow

```text
Dossier entrant (claim.json, police, devis, images)
      │
      ▼
Validation & ingestion ....................... invalid_input (PipelineError)
      │
      ▼
Spécialistes (formulaire, document, image) ... low_quality, extraction_failed
      │
      ▼
EvidenceStore (validé contre contracts/evidence-store.schema.json)
      │
      ▼
Auditeur de cohérence ........................ ambiguous / inconsistent
      │
      ▼
Raisonneur de contrat (BM25 + règles de garantie)
      │
      ▼
Agrégateur de fraude (signaux pondérés & seuils documentés)
      │
      ▼
Arbitre aveugle (ne lit que le store) ........ citation_invalid → human_review
      │
      ▼
Décision + Routage + Citations vérifiées + Projet de lettre
```

La chaîne principale est **100 % déterministe** : aucun appel externe à un LLM n'est requis, garantissant une latence d'environ `1,5 ms` par dossier et une reproductibilité bit-à-bit. Les fichiers du kit de départ (`BRIEF.md`, `ARCHITECTURE.md`, `EVALUATION.md`, `contracts/`, `data/`) ont été conservés intacts.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Getting Started

### Prerequisites

- **Python 3.10 ou plus récent** (`python3 --version`)
- **Git**

Aucune dépendance externe n'est obligatoire pour exécuter le cœur, la CLI, l'interface Web HTML locale et la suite de tests.

### Installation

1. Cloner le fork sur la branche de l'équipe **`BRANCH_Super-i`** :
   ```bash
   git clone -b BRANCH_Super-i https://github.com/imad-elades/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge.git
   cd HackShield-Graduate-Hackathon-2026-Data-AI-Challenge
   ```
   > **Note de livraison (consigne organisateurs) :** ce travail est livré via notre fork sur la branche `BRANCH_Super-i` (sans demande d'accès en écriture sur le dépôt central).

2. *(Optionnel)* Installer le support d'images raster / PDF ou le service FastAPI :
   ```bash
   python3 -m pip install -r requirements.txt      # optionnel (Pillow, pypdf)
   python3 -m pip install -r requirements-api.txt  # optionnel (FastAPI, Uvicorn, python-multipart)
   ```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Usage

### 1. Interface Web HTML locale (recommandée pour tester visuellement)

Lance une interface interactive sans dépendance externe pour exécuter les dossiers officiels ou soumettre un sinistre personnalisé (formulaire, devis, upload d'image) :

```bash
python3 vericlaim-ui/server.py --port 8000
```
Ouvrir ensuite **http://127.0.0.1:8000** dans le navigateur.

### 2. Ligne de commande (CLI)

```bash
# Exécuter les 4 dossiers officiels du jeu synthétique
python3 -m vericlaim.cli run-all --out results/official

# Exécuter un dossier avec affichage de la lettre générée
python3 -m vericlaim.cli run --claim CLM-SYN-003 --letter

# Exécuter le dossier de démonstration autonome
python3 -m vericlaim.cli run-folder data/sample-claim --letter

# Lister les dossiers en attente de revue humaine ou fraude
python3 -m vericlaim.cli review --out results/official
```

### 3. Service HTTP FastAPI (7 routes + Swagger `/docs`)

```bash
python3 -m pip install -r requirements-api.txt
python3 -m vericlaim.service --port 8000
# Documentation interactive : http://127.0.0.1:8000/docs
```

Routes exposées : `POST /claims`, `POST /claims/{id}/documents`, `POST /claims/{id}/analyze`, `GET /claims/{id}`, `GET /claims/{id}/evidence`, `GET /claims/{id}/decision`, `POST /claims/{id}/review`.

*(Alternative sans FastAPI : `python3 -m vericlaim.cli serve --port 8000` expose `/health`, `POST /claims` et `GET /claims/{id}`.)*

### 4. Tests automatisés & Évaluation complète

```bash
# Suite de tests unitaires (pipeline, traçabilité, détecteur, service HTTP, UI locale)
python3 -m unittest discover -s tests -v

# Régénération des 50 cas synthétiques, métriques, comparatif et tableau de bord
python3 scripts/generate_cases.py
python3 scripts/evaluate.py
python3 scripts/compare.py
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Résultats sur les cas synthétiques & Évaluation

### Jeu officiel fourni (`data/synthetic-dataset/`)

| Dossier | Attendu | Décision & Routage observés | Score de fraude | Montant éligible | Clauses citées | Sortie JSON |
| --- | --- | --- | --- | --- | --- | --- |
| `CLM-SYN-001` | `covered / automatic` | `covered / automatic` | `0.00 (low)` | `1550 EUR` | `C-01`, `C-05` | [CLM-SYN-001.json](results/official/CLM-SYN-001.json) |
| `CLM-SYN-002` | `undetermined / human_review` | `undetermined / human_review` | `0.00 (unknown)` | `n/a` | `C-03` | [CLM-SYN-002.json](results/official/CLM-SYN-002.json) |
| `CLM-SYN-003` | `undetermined / fraud_review` | `undetermined / fraud_review` | `1.00 (high)` | `n/a` | `C-01`, `C-04` | [CLM-SYN-003.json](results/official/CLM-SYN-003.json) |
| `CLM-SYN-004` | `not_covered / automatic` | `not_covered / automatic` | `0.00 (low)` | `n/a` | `C-02` | [CLM-SYN-004.json](results/official/CLM-SYN-004.json) |

### Jeu étendu (50 dossiers synthétiques générés) & Perturbations

- **Exactitude des décisions, du routage et du niveau de fraude :** `100.0 %` (voir [results/metrics.md](results/metrics.md))
- **Citations valides & clauses requises présentes :** `100.0 %`
- **Faux positifs de signal de fraude sur cas sains :** `0.0 %`
- **Stabilité sous paraphrase et bruit :** `100.0 %` (`90/90`)
- **Perturbations contrôlées réussies :** `7/7` (pièce retirée, image illisible `low_quality`, devis antérieur, type non supporté, police absente, citation inventée retirée, décision non soutenue rejetée `citation_invalid`)
- **Latence moyenne :** `1.45 ms` (`p95 = 1.06 ms`)
- **Tableau de bord interactif des résultats :** [results/dashboard.html](results/dashboard.html) · **Comparaison chaîne naïve :** [results/comparison.md](results/comparison.md)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Jeux de données & Détecteur optionnel

- **Jeu synthétique & dossier de démo :** [data/synthetic-dataset/README.md](data/synthetic-dataset/README.md) et [data/sample-claim/](data/sample-claim/).
- **Jeu recommandé VehiDE :** les instructions de téléchargement reproductibles sont dans [data/vehide/README.md](data/vehide/README.md). Aucune image issue de VehiDE n'est committée dans le dépôt.
- **Détecteur visuel optionnel (`vericlaim/agents/detector_agent.py`) :** éteint par défaut, basé sur le modèle public `vineetsarpal/yolov11n-car-damage` (poids non committés). Il agit uniquement comme signal d'appui (`ev-image-<n>-detector`) et déclenche une revue humaine en cas de désaccord avec la segmentation. Mesuré sur 18 photos réelles annotées à la main : précision `0.67`, rappel `0.67`, faux positifs `0.17` sur voitures saines, `190 ms/image` ([results/vision-metrics.md](results/vision-metrics.md)).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Structure du dépôt & Documentation Hackathon

| Chemin | Rôle |
| --- | --- |
| `vericlaim/` | Cœur déterministe : ingestion, agents, contrat BM25, fraude, arbitre aveugle, lettre, CLI |
| `vericlaim/service/` | Enveloppe HTTP FastAPI (7 routes) au-dessus du cœur |
| `vericlaim-ui/` | Interface Web HTML locale (`server.py` + `index.html`) |
| `contracts/` | Contrat JSON de l'interface entre agents ([evidence-store.schema.json](contracts/evidence-store.schema.json)) |
| `tests/` | Suite de tests unitaires (pipeline, traçabilité, détecteur, service HTTP, UI) |
| `scripts/` | Génération des cas, évaluation, ablations, comparatif naïf, rapport & vidéo |
| `results/` | Résultats officiels (`CLM-SYN-001..004`), métriques, comparatif, `dashboard.html` |
| `docs/` | Vidéo [DEMO_vericlaim.mp4](docs/DEMO_vericlaim.mp4), figures, transcription service et source LaTeX [rapport.tex](docs/rapport/rapport.tex) |
| Documentation du kit | [BRIEF.md](BRIEF.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [DATASETS.md](DATASETS.md) · [EVALUATION.md](EVALUATION.md) · [EVALUATOR_GUIDE.md](EVALUATOR_GUIDE.md) · [RESULTS_EXPECTATIONS.md](RESULTS_EXPECTATIONS.md) · [SUBMISSION.md](SUBMISSION.md) · [SOLUTION.md](SOLUTION.md) |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Roadmap & Limites assumées

- **Analyse d'image par défaut :** segmentation couleur adaptée aux illustrations synthétiques et dommages marqués, mais insuffisante sur photos réelles complexes sans le détecteur optionnel (`VERICLAIM_DETECTOR=1`).
- **Jeu généré :** les étiquettes des 50 cas générés dérivent du même cahier des charges que le prototype (mesure de conformité aux règles, et non d'exactitude métier sur sinistres réels).
- **Modalités :** l'audio n'est pas traité dans cette version.
- **Calcul de fraude :** non calculé lorsqu'un dossier est d'emblée hors périmètre d'indemnisation (ex. exclusion claire), les anomalies restant consignées.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Rapport PDF & Conformité

Le rapport complet (incluant le tableau nominatif de l'équipe avec adresses email, l'architecture, le protocole expérimental, les métriques, exemples d'erreurs/faux positifs, coûts, latence et limites) est compilable depuis [docs/rapport/rapport.tex](docs/rapport/rapport.tex) :

```bash
cd docs/rapport
tectonic -X compile rapport.tex
```

Conformément aux consignes de confidentialité du hackathon (**aucune donnée personnelle, email personnel, mot de passe, clé API ou dataset non autorisé sur GitHub**), le PDF compilé contenant les adresses email des membres et `equipe.tex` sont exclus via `.gitignore` et transmis directement selon la procédure de soumission.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Contact & Équipe

- **Équipe (Squad Name) :** `Super-i`
- **Membres :** Imad El Ades, Salah Atamane
- **Branche de soumission :** [`BRANCH_Super-i`](https://github.com/imad-elades/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge/tree/BRANCH_Super-i)
- **Dépôt fork :** [imad-elades/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge](https://github.com/imad-elades/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge)
- **Contact organisation HackShield :** `axahackshield.hackthon@axa.com`

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Acknowledgments

- [HackShield Graduate Hackathon 2026 — AXA](https://github.com/BendaoudHamza/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge) (kit de départ, contrats d'interface et cas officiels)
- [othneildrew/Best-README-Template](https://github.com/othneildrew/Best-README-Template) (structure du README)
- [VehiDE Dataset](data/vehide/README.md) & [`vineetsarpal/yolov11n-car-damage`](https://huggingface.co/vineetsarpal/yolov11n-car-damage) (références vision)

<p align="right">(<a href="#readme-top">back to top</a>)</p>
