# clip-automaat

Maakt elke dag om 7:30, 12:30 en 19:30 (Nederlandse tijd) clips voor Clip Army-campagnes
en post ze op YouTube Shorts en Instagram Reels via de officiële API's.

## Hoe het werkt

1. GitHub Actions start het script op de vaste tijden (`.github/workflows/post.yml`).
2. Het script haalt het bronmateriaal van de campagne op, maakt per platform een eigen
   clip (9:16, Nederlandse tekst in beeld) en post die.
3. Je krijgt een mail (een GitHub-issue) met de links en de tijd waarvoor je ze bij
   Clip Army moet indienen (binnen 3 uur).
4. Elke clip wordt bewaard in een release per maand, en staat in `log/posts.csv`.
5. Elke maandag wordt de Instagram-token automatisch verlengd (`token.yml`).

## Zelf bedienen

- **Pauzeren:** zet `"paused": true` in `config.json`.
- **Handmatig testen:** tab *Actions* > *Clips posten* > *Run workflow*.
  - `test`: alleen YouTube, privé.
  - `droog`: alleen clips maken, niets posten (download ze onder *Artifacts*).
  - `live`: echt posten op beide platforms.
- **Campagne stoppen:** zet `"enabled": false` bij die campagne in `config.json`.

## Sleutels (Settings > Secrets and variables > Actions)

`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`, `IG_ACCESS_TOKEN`, `GH_PAT`.
Zet ze nooit in de code of in een chat.
