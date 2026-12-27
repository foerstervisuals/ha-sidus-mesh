# Sidus Mesh (YAML)

Eigene Home-Assistant-Integration für Aputure- und amaran-Lampen im Sidus-Bluetooth-Mesh.
Die Einrichtung läuft vollständig über `configuration.yaml`.

**Stand:** Die Lampensteuerung läuft mit der INFINIBAR PB12. Die Akku-Entitäten (ab 0.2.0) sind noch nicht an einer echten Lampe geprüft, automatische Tests gibt es nicht.

## Einrichten

1. PB12 in amaran Desktop anlegen oder importieren.
2. `python3 tools/export_sidus_yaml.py` auf diesem Computer ausführen (Windows: `py`).
   Das Skript liest die lokale Datenbank und schreibt `sidus_mesh_export.yaml`.
   Findet es unter macOS nichts, den Pfad zu `amaran.db` mit `--db` angeben.
   **Die Exportdatei enthält die Schlüssel des Lampennetzes und gehört nie in ein Repository.**
3. Dieses Repository in HACS als benutzerdefiniertes Repository (Kategorie „Integration“) eintragen und herunterladen.
   Alternativ `custom_components/sidus_mesh` nach `/config/custom_components/` kopieren.
4. Den Block aus der Exportdatei in `configuration.yaml` übernehmen. Die beiden Schlüssel gehören in `secrets.yaml`.
5. amaran Desktop, die amaran-App und Sidus Link schließen.
6. Konfiguration prüfen und Home Assistant neu starten.

## Optionen

| Option | Standard | Bedeutung |
|---|---|---|
| `net_key`, `app_key` | Pflicht | Schlüssel des Lampennetzes, in Anführungszeichen |
| `source_address` | `0x7E10` | Absenderadresse; `0x0001` ist die Adresse der App |
| `initial_sequence` | `1` | Erste Nachrichtennummer |
| `lights[].name` | Pflicht | Name der Lampe |
| `lights[].node_address` | Pflicht | Adresse der Lampe im Mesh |
| `lights[].min_kelvin`, `max_kelvin` | `2000`, `10000` | Farbtemperaturbereich |
| `lights[].color` | `true` | Lampe kann Farbe |
| `lights[].battery` | `true` | Entitäten für Akkustand, Restlaufzeit und Netzteil anlegen |
| `lights[].effects` | alle für die PB12 | Liste der angebotenen Effekte |

## Maximale Helligkeit

Jede Lampe hat eine Entität „Maximale Helligkeit“ (10 bis 100 %). Der Wert richtet sich nach der empfundenen Helligkeit: Bei 50 % gibt die Lampe höchstens 25 % ihrer Leistung ab.
Die niedrigste Helligkeit bleibt unverändert.
Die Grenze gilt nur für Befehle aus Home Assistant, nicht für die App oder die Tasten an der Lampe.

## Pixel-Effekte

Die Effektliste enthält sieben Pixel-Effekte, zum Beispiel „Pixel: Rainbow“. Eigene Farben kommen pro Lampe in die YAML:

```yaml
pixel_effects:
  - name: "Neon Lauflicht"
    type: two_pixel_chase
    colors: [[300, 100], [185, 100]]
    speed: 200
  - name: "Teal Orange"
    type: color_fade
    colors: [[180, 90], [28, 95]]
```

Jede Farbe besteht aus Farbton (0 bis 360) und Sättigung (0 bis 100).

| `type` | Farben | `background` |
|---|---|---|
| `color_fade`, `color_cycle` | 2 | nein |
| `one_pixel_chase` | 1 | optional, sonst schwarz |
| `two_pixel_chase` | 2 | optional, sonst schwarz |
| `three_pixel_chase` | 3 | optional, sonst schwarz |

Der Regler „Pixel-Tempo“ stellt das Tempo von Color fade, Rainbow und den Lauflichtern ein (1 bis 500 cm/s, Standard 50).
Mit `speed` bekommt ein eigener Effekt ein festes Tempo. Color cycle und Fire haben kein einstellbares Tempo.

Nicht enthalten: frei setzbare einzelne Pixel, Richtung der Pixel-Effekte, Koppeln neuer Lampen.
