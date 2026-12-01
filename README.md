# Suivi de la musique arménienne (dépôt privé)

Chaque lundi, GitHub lance `suivi.py` (bibliothèque standard de Python, aucune clé) :

- `nouveautes` : albums et titres récents des artistes de `artistes.json`, sur Deezer et Apple → `nouveautes.json`.
- `liens` : vérifie une partie des identifiants de `pistes.json` → `etat/liens-morts.json`.
  Un lien n'est déclaré mort qu'après deux passages négatifs.

`artistes.json` et `pistes.json` sont produits sur l'ordinateur par `scripts/nouveautes.py exporter`.
Aucun audio, aucune donnée de Yerker, aucun secret ici.

Passage manuel : onglet Actions → Suivi hebdomadaire → Run workflow.
