# Resultats mesures

Genere le 2026-12-09 10:24 UTC (version 1.0.0).

## Jeu officiel (4 dossiers)

| dossier | attendu | observe | fraude | citations requises |
| --- | --- | --- | --- | --- |
| CLM-SYN-001 | covered / automatic | covered / automatic | 0.00 (low) | C-01, C-05 |
| CLM-SYN-002 | undetermined / human_review | undetermined / human_review | 0.00 (unknown) | C-03 |
| CLM-SYN-003 | undetermined / fraud_review | undetermined / fraud_review | 1.00 (high) | C-01, C-04 |
| CLM-SYN-004 | not_covered / automatic | not_covered / automatic | 0.00 (low) | C-02 |

## Jeu genere (50 dossiers)

- exactitude des decisions: 100.0 %
- exactitude du routage: 100.0 %
- exactitude du niveau de fraude: 100.0 %
- citations valides: 100.0 %
- clauses requises presentes: 100.0 %
- faux positifs de signal sur cas sains: 0.0 %
- stabilite sous paraphrase et bruit: 100.0 % (90/90)

## Exploitation

- latence moyenne: 1.45 ms, p95 1.06 ms
- perturbations reussies: 7/7


## Ablations

| brique retiree | routages modifies |
| --- | --- |
| sans_agent_image | 15/50 (30 %) |
| sans_auditeur_coherence | 20/50 (40 %) |

## Perturbations

| perturbation | attendu | resultat |
| --- | --- | --- |
| P1_piece_retiree | undetermined + revue humaine, clause C-03 | OK (undetermined/human_review) |
| P2_image_illisible | etat low_quality enregistre, decision degradee, chaine non interrompue | OK (etats=['low_quality'] route=human_review) |
| P3_devis_anterieur | signal estimate_before_incident et revue humaine | OK (signaux=['estimate_before_incident'] route=human_review) |
| P4_type_non_supporte | invalid_input a l'ingestion | OK (invalid_input) |
| P5_police_absente | invalid_input a l'ingestion | OK (invalid_input) |
| P6_citation_inventee | citation inventee retiree, decision rendue sans erreur | OK (citations=8 route=automatic erreurs=0) |
| P7_decision_non_soutenue | etat citation_invalid, sortie rejetee, revue humaine | OK (etats=['citation_invalid'] route=human_review) |
