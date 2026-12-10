# Detecteur d'images optionnel, mesures sur photos reelles

Modele: `yolov11n-car-damage.pt` (public, non livre), seuil de confiance 0.5.
Jeu: 18 photos annotees a la main (6 avec dommage, 12 sans), 2 exclue(s) (photo sans vehicule).

| mesure | valeur |
| --- | --- |
| vrais positifs / faux negatifs | 4 / 2 |
| faux positifs / vrais negatifs | 2 / 10 |
| precision | 0.67 |
| rappel | 0.67 |
| specificite | 0.83 |
| taux de faux positifs sur les voitures saines | 0.17 |
| temps par image, moyenne | 190 ms |
| temps par image, maximum | 2249 ms |
| part des dossiers routes en revue par le garde-fou | 60 % |

| photo | etiquette | detection | confiance max | segmentation | revue |
| --- | --- | --- | --- | --- | --- |
| images_001_images_001.jpg | absent | absent | 0.00 | minor | oui |
| images_001_images_007.jpg | absent | absent | 0.00 | refusee: low_quality: image floue (nettete 4.2) : images_001_images_007.jpg | oui |
| images_002_images_001.jpg | absent | absent | 0.00 | none | non |
| images_002_images_007.jpg | present | absent | 0.00 | none | non |
| images_003_images_001.jpg | absent | present | 0.81 | none | oui |
| images_003_images_007.jpg | present | absent | 0.00 | refusee: low_quality: image floue (nettete 3.1) : images_003_images_007.jpg | oui |
| images_005_images_001.jpg | absent | absent | 0.00 | none | non |
| images_005_images_007.jpg | absent | present | 0.51 | refusee: low_quality: image floue (nettete 5.7) : images_005_images_007.jpg | oui |
| images_007_images_001.jpg | absent | absent | 0.00 | refusee: low_quality: image floue (nettete 5.2) : images_007_images_001.jpg | oui |
| images_007_images_007.jpg | present | present | 0.51 | refusee: low_quality: image floue (nettete 4.2) : images_007_images_007.jpg | oui |
| images_009_images_001.jpg | absent | absent | 0.00 | none | non |
| images_009_images_007.jpg | absent | absent | 0.00 | none | non |
| images_011_images_001.jpg | absent | absent | 0.00 | none | non |
| images_011_images_007.jpg | present | present | 0.68 | refusee: low_quality: image floue (nettete 5.5) : images_011_images_007.jpg | oui |
| images_013_images_001.jpg | absent | absent | 0.00 | severe | oui |
| images_013_images_007.jpg | present | present | 0.51 | severe | non |
| images_015_images_001.jpg | no_car | absent | 0.00 | none | non |
| images_015_images_007.jpg | no_car | present | 0.51 | none | oui |
| images_017_images_001.jpg | absent | absent | 0.00 | refusee: low_quality: image floue (nettete 4.7) : images_017_images_001.jpg | oui |
| images_017_images_007.jpg | present | present | 0.72 | refusee: low_quality: image floue (nettete 3.0) : images_017_images_007.jpg | oui |
