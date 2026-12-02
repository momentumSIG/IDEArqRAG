"""SQLite gazetteer built from a public source (IGN API by default).

The database schema is intentionally small and stable:

    places(id, name, ascii, alts, lat, lon, fclass, fcode, admin1,
           population, norm_name, norm_ascii)

``scripts/build_gazetteer.py`` creates it. The runtime only reads it, so the
RAG evaluation never depends on the network.
"""
from __future__ import annotations

import json
import os
import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from typing import List, Optional

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DB = os.path.join(_REPO_ROOT, "data", "geo", "cache", "gazetteer.db")


def fold(text: str) -> str:
    """Lowercase and strip accents, so 'Jaén' and 'jaen' compare equal."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)
    ).lower().strip()


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float
    fclass: str
    fcode: str
    admin1: str
    population: int

    @property
    def is_city(self) -> bool:
        # P = populated place; PPL* covers PPL, PPLA, PPLA2, PPLA3, PPLA4, PPLA5.
        return self.fclass == "P" and self.fcode.startswith("PPL")


def default_db_path() -> str:
    return os.environ.get("GEO_GAZETTEER_DB", DEFAULT_DB)


class Gazetteer:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or default_db_path()
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(
                "gazetteer not found: %s (run scripts/build_gazetteer.py)" % self.db_path
            )

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    @property
    def source(self) -> str:
        """Short source label from the manifest next to the DB."""
        manifest = os.path.join(os.path.dirname(self.db_path), "gazetteer.manifest.json")
        try:
            with open(manifest, encoding="utf-8") as fh:
                raw = str(json.load(fh).get("source") or "")
        except (OSError, ValueError):
            return "unknown"
        if "api-features.ign.es" in raw:
            return "ign"
        if "geonames" in raw.lower():
            return "geonames"
        return raw or "unknown"

    def resolve(self, name: str, limit: int = 8) -> List[Place]:
        """Return every candidate for ``name``, most populated first.

        Never collapses a city and its province into one row: the caller
        decides, and the CLI/agent can show the ambiguity.
        """
        q = fold(name)
        if not q:
            return []
        with closing(self._connect()) as con:
            rows = con.execute(
                "SELECT name, lat, lon, fclass, fcode, admin1, population "
                "FROM places WHERE norm_name = ? OR norm_ascii = ? "
                "ORDER BY population DESC, name LIMIT ?",
                (q, q, limit),
            ).fetchall()
            if not rows:
                rows = con.execute(
                    "SELECT name, lat, lon, fclass, fcode, admin1, population "
                    "FROM places WHERE alts LIKE ? "
                    "ORDER BY population DESC, name LIMIT ?",
                    ("%" + name + "%", limit),
                ).fetchall()
        return [Place(**dict(row)) for row in rows]

    def resolve_city(self, name: str) -> Optional[Place]:
        """Best populated-place candidate, or None. The province is ignored."""
        places = [p for p in self.resolve(name) if p.is_city]
        return max(places, key=lambda p: p.population) if places else None

    def city_names(self, min_population: int = 1000) -> List[Place]:
        """Administrative seats used to find a city name inside a question.

        Only PPLA/PPLA2/PPLA3 (the IGN builder assigns these by population:
        >=100k, >=10k, >=1k) with a minimum population are returned. Generic
        populated places (PPL) and hamlets add noise ("Costa" inside "Ca Na
        Costa") without adding real city coverage. Longest names come first,
        so "Santa Cruz de Tenerife" wins over "Santa Cruz".
        """
        with closing(self._connect()) as con:
            rows = con.execute(
                "SELECT name, lat, lon, fclass, fcode, admin1, population "
                "FROM places WHERE fclass = 'P' "
                "AND fcode IN ('PPLA', 'PPLA2', 'PPLA3') AND population >= ? "
                "ORDER BY LENGTH(name) DESC, population DESC",
                (min_population,),
            ).fetchall()
        return [Place(**dict(row)) for row in rows]


def resolve_place(name: str, db_path: Optional[str] = None) -> Optional[Place]:
    return Gazetteer(db_path).resolve_city(name)
