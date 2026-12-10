# Comparaison avec une chaine naive

Chaine complete = EvidenceStore, arbitre aveugle, validateur de citations, auditeur de coherence, score de fraude. Chaine naive = meme tache sans ces garde-fous.

| jeu | dossiers | decisions correctes (complete) | decisions correctes (naive) | revue humaine (complete) |
| --- | --- | --- | --- | --- |
| officiels | 4 | 100 % | 50 % | 50 % |
| generes | 50 | 100 % | 30 % | 60 % |
| portefeuille | 100 | 100 % | 80 % | 20 % |

## Portefeuille de 100 dossiers

- citations produites par la chaine complete: 775, dont invalides: 0
- citations produites par la chaine naive: 400, dont verifiables dans un store: 0
- montants payes a tort par la chaine naive: 120660 EUR
- cout de revue a 25 EUR par dossier: 5.00 EUR par dossier traite
- acceptations automatiques erronees: complete 0, naive 20

Hypothese de cout utilisee pour la revue humaine: 25 EUR par dossier.
