"""Imports every models module so Base.metadata is complete for Alembic autogenerate."""

from app.db.base import Base

__all__ = ["Base"]
