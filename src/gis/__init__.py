"""Deterministic GIS helpers for the RAG-IDEArq project.

This package is deliberately light: point-to-point distances and a SQLite
gazetteer use only the standard library. Heavy geometry (buffers, spatial
joins) belongs in a separate, optional layer; the retrieval path must not
depend on it.
"""
from .distance import haversine_km
from .gazetteer import Gazetteer, Place, default_db_path, resolve_place

__all__ = ["Gazetteer", "Place", "default_db_path", "resolve_place", "haversine_km"]
