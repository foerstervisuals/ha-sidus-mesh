# Sidus Mesh (YAML)

Eigene Home-Assistant-Integration für Aputure- und amaran-Lampen im Sidus-Bluetooth-Mesh.
Die Einrichtung läuft vollständig über `configuration.yaml`.

**Stand: ungetestet.** Weder die automatischen Tests noch ein Test mit einer echten Lampe sind gelaufen.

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
| `lights[].effects` | alle für die PB12 | Liste der angebotenen Effekte |

Nicht enthalten: einzelne Pixel, eigene Effekte, Koppeln neuer Lampen.
