# Sidus Mesh (YAML)

Eigene Home-Assistant-Integration für Aputure- und amaran-Lampen im Sidus-Bluetooth-Mesh.

Inoffizielles Projekt, nicht mit Aputure, amaran oder Sidus Link verbunden.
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
    background: [250, 100]
    background_brightness: 10
    speed: 300
    direction: loop
  - name: "Teal Orange"
    type: color_fade
    colors: [[180, 90], [28, 95]]
```

Jede Farbe besteht aus Farbton (0 bis 360) und Sättigung (0 bis 100).

| `type` | Farben | `background` |
|---|---|---|
| `color_fade`, `color_cycle` | 2 bis 4 | nein |
| `one_pixel_chase` | 1, oder 2 für zwei Punkte (Double) | optional, sonst schwarz |
| `two_pixel_chase` | 2 | optional, sonst schwarz |
| `three_pixel_chase` | 3 | optional, sonst schwarz |
| `rainbow` | keine | nein |

`direction` ist `left` oder `right`, bei den Lauflichtern auch `loop`.
`length` gilt nur für Lauflichter: `short`, `medium` (Standard) oder `long`. Mit zwei Punkten geht `long` nicht.
`duration` (0,1 bis 10 Sekunden, Standard 2) und `transition` (`step` oder `smooth`, Standard `step`) gelten nur für `color_cycle`.

Der Regler „Pixel-Tempo“ stellt das Tempo von Color fade, Rainbow und den Lauflichtern ein (1 bis 640 cm/s, Standard 100).
Mit `speed` bekommt ein eigener Effekt ein festes Tempo. Color cycle nutzt stattdessen `duration`, Fire hat kein einstellbares Tempo.

## Lichtmixer

Die Integration bringt die Karte „Sidus Mixer“ mit. Eine eigene Dashboard-Ansicht dafür:

```yaml
title: Mixer
path: mixer
icon: mdi:tune-vertical
type: panel
cards:
  - type: custom:sidus-mixer
```

- Ein Tipp auf eine Lampe oben nimmt sie in die Steuerung auf oder heraus.
- Strobe, Blinder, Turbo und Blackout wirken nur, solange die Taste gehalten wird.
- „Neuer Effekt“ öffnet den Editor für Lauflichter, Farbverläufe, Farbwechsel, Regenbogen und frei bemalte Pixel (32 pro Lampe). Gedrückt halten bearbeitet ein eigenes Pad. Dafür sind Administratorrechte nötig.
- Presets speicherst du durch Halten, ein Tipp ruft sie ab. Sie liegen im Benutzerprofil von Home Assistant.
- Tap-Tempo rechnet mit 120 cm Lampenlänge: ein Durchlauf pro Schlag.

## DMX über das Netzwerk

Home Assistant kann die Lampen als virtuelle DMX-Lampen mit je 8 Kanälen anbieten und empfängt dafür Art-Net (UDP-Port 6454):

```yaml
sidus_mesh:
  dmx:
    universe: 0
  lights:
    - name: "INFINIBAR PB12-A"
      node_address: 2
      dmx_address: 1
```

| Kanal | Funktion |
|---|---|
| 1 | Dimmer, nur 0 schaltet aus |
| 2 bis 4 | Rot, Grün, Blau; Schwarz dimmt auf das Minimum, statt auszuschalten |
| 5 | Weiß: 0 aus, 1 bis 255 von 2000 bis 10000 K |
| 6 | Effekt: 0 aus, danach je 5 Werte pro Effekt |
| 7 | Pixel-Tempo: 0 unverändert, 1 bis 255 von 1 bis 640 cm/s |
| 8 | Strobe ab 128 |

### LedFx

Für Licht zur Musik zusätzlich `hold_peaks: true` unter `dmx` setzen. Dann gewinnt zwischen zwei Befehlen das hellste Bild, damit Beats sichtbar bleiben.
Gerät in LedFx: Typ Art-Net, ein Pixel pro Lampe, Universe 0, `pre_amble` 255, `post_amble` 0,0,0,0 und `pixels_per_device` 1. Die Lampen brauchen aufeinanderfolgende Adressen (1, 9, 17).

### Hinweise

Strobe hat Vorrang vor Effekt, Weiß und Farbe. Den Wert für jeden Effekt zeigt das Attribut `dmx_effects` der Lampe.
Die Lampen nehmen etwa 5 Befehle pro Sekunde an. Schnelle Fades werden deshalb stufig. Jedes Gerät im Netzwerk kann Art-Net senden.

Nicht enthalten: Effekte im Speicher der Lampe, Koppeln neuer Lampen.
