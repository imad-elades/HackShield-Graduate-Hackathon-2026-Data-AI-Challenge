# Checklist de rendu

## A remettre

- [ ] depot lisible avec instructions d'installation ;
- [ ] prototype executable sur au moins un dossier complet ;
- [ ] schema ou contrat de l'EvidenceStore ;
- [ ] au moins une decision avec citations verifiables ;
- [ ] score de fraude et explication des signaux ;
- [ ] cas d'erreur ou de revue humaine ;
- [ ] evaluation avec protocole et chiffres ;
- [ ] limites, cout, latence et risques ;
- [ ] presentation de 5 a 8 minutes ;
- [ ] aucune donnee personnelle ni secret dans le depot.

## Format de demonstration

1. Presenter le dossier entrant.
2. Montrer les sorties des specialistes.
3. Montrer l'EvidenceStore et les identifiants de preuves.
4. Afficher la decision, les citations et le score de fraude.
5. Executer un cas degrade et expliquer le comportement attendu.

## Questions de soutenance

- Quelle partie est deterministe et quelle partie est probabiliste ?
- Comment empechez-vous l'arbitre d'utiliser une piece brute ?
- Comment detectez-vous une citation inventee ?
- Quels cas doivent obligatoirement etre transmis a un humain ?
- Qu'avez-vous mesure, et quelles erreurs restent non mesurees ?

## Rendu de l'equipe Super-i

| element demande | ou il se trouve |
| --- | --- |
| depot lisible avec instructions d'installation | `README.md`, `SOLUTION.md` |
| prototype executable sur au moins un dossier complet | `python3 -m vericlaim.cli run-folder data/sample-claim` |
| schema ou contrat de l'EvidenceStore | `contracts/evidence-store.schema.json`, valide a chaque execution (`vericlaim/schema.py`) |
| au moins une decision avec citations verifiables | `results/official/CLM-SYN-001.json`, citations controlees par `vericlaim/arbiter.py` |
| score de fraude et explication des signaux | `vericlaim/fraud.py`, section 6 du rapport |
| cas d'erreur ou de revue humaine | `results/official/CLM-SYN-002.json`, `CLM-SYN-003.json` |
| evaluation avec protocole et chiffres | `scripts/evaluate.py`, `results/metrics.md`, section 7 et 8 du rapport |
| service HTTP avec les sept routes | `vericlaim/service/`, `requirements-api.txt`, `python3 -m vericlaim.service --port 8000`, 12 tests dedies |
| limites, cout, latence et risques | section 9 du rapport |
| aucune donnee personnelle ni secret dans le depot | dossier `data/` entierement synthetique, `.env.example` sans valeur |

Reponse courte aux questions de soutenance:

- Partie deterministe: tout le chemin de decision (orchestrateur, extraction,
  regles de garantie, score, arbitre). Aucun modele probabiliste n'est utilise.
- L'arbitre ne recoit que le contenu de l'EvidenceStore; le test
  `tests/test_pipeline.py::TraceabilityTest::test_arbiter_runs_without_raw_files`
  rend les pieces illisibles avant l'arbitrage.
- Une citation inventee est detectee a la validation, retiree a la reprise, et
  si la decision perd son appui elle est rejetee et transmise en revue humaine.
- Revue humaine obligatoire: piece indispensable absente, incoherence
  materielle, risque de fraude moyen ou eleve, couverture indeterminee.
