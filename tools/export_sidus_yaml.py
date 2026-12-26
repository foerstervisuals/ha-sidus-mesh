#!/usr/bin/env python3
"""Create the sidus_mesh YAML from the local amaran Desktop database."""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys


def find_database() -> Path:
    """Return the most recently used amaran Desktop database."""
    roots = [Path.home() / "Library/Application Support/amaran Desktop"]
    roots += [
        Path(os.environ[variable]) / "amaran Desktop"
        for variable in ("APPDATA", "LOCALAPPDATA")
        if variable in os.environ
    ]
    databases = [path for root in roots for path in root.glob("*/amaran.db")]
    if not databases:
        sys.exit("amaran.db nicht gefunden. Pfad mit --db angeben.")
    return max(databases, key=lambda path: path.stat().st_mtime)


def normalize_key(value: str | bytes) -> str:
    """Return a mesh key as 32 lowercase hex characters."""
    text = value.hex() if isinstance(value, bytes) else str(value)
    return text.lower().removeprefix("0x").replace("-", "").replace(":", "")


def read_rows(database: Path, query: str) -> list[sqlite3.Row]:
    """Run a query without modifying the database."""
    with closing(
        sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)
    ) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(query).fetchall()


def lights_of_mesh(
    mesh: sqlite3.Row, lights: list[sqlite3.Row], mesh_count: int
) -> list[sqlite3.Row]:
    """Return the lights that belong to a mesh."""
    if mesh_count == 1:
        return lights
    if (
        not lights
        or not {"uuid"} <= set(mesh.keys())
        or "mesh_uuid" not in lights[0].keys()
    ):
        sys.exit("Mehrere Netze gefunden, die Zuordnung der Lampen ist nicht lesbar.")
    return [light for light in lights if light["mesh_uuid"] == mesh["uuid"]]


def render_yaml(mesh: sqlite3.Row, lights: list[sqlite3.Row]) -> str:
    """Return the configuration for one mesh."""
    lines = [
        "sidus_mesh:",
        f'  net_key: "{normalize_key(mesh["net_key"])}"',
        f'  app_key: "{normalize_key(mesh["app_key"])}"',
        "  lights:",
    ]
    for light in lights:
        name = json.dumps(light["name"] or "Sidus Light", ensure_ascii=False)
        lines += [
            f"    - name: {name}",
            f"      node_address: {int(str(light['node_address']), 0)}",
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """Write one configuration block per mesh."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="path to amaran.db")
    parser.add_argument("--output", type=Path, default=Path("sidus_mesh_export.yaml"))
    arguments = parser.parse_args()

    database = (arguments.db or find_database()).expanduser().resolve()
    try:
        meshes = [
            mesh
            for mesh in read_rows(database, "SELECT * FROM mesh")
            if mesh["net_key"] and mesh["app_key"]
        ]
        lights = [
            light
            for light in read_rows(database, "SELECT * FROM fixtures")
            if light["node_address"]
        ]
    except sqlite3.Error as error:
        sys.exit(f"Datenbank nicht lesbar: {error}")

    blocks = [
        render_yaml(mesh, mesh_lights)
        for mesh in meshes
        if (mesh_lights := lights_of_mesh(mesh, lights, len(meshes)))
    ]
    if not blocks:
        sys.exit("Keine Lampen gefunden. Ist die Lampe in amaran Desktop angelegt?")
    arguments.output.write_text("\n".join(blocks), encoding="utf-8")
    print(f"{len(blocks)} Netz(e) nach {arguments.output.resolve()} geschrieben.")
    print("Die Datei enthält die Schlüssel deines Lampennetzes. Nicht weitergeben.")


if __name__ == "__main__":
    main()
