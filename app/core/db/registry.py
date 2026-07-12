"""Imports every models module so Base.metadata is complete for Alembic autogenerate."""

from app.core.db.base import Base
from app.domains.businesses.models import Business
from app.domains.entries.models import Entry
from app.domains.users.models import User

__all__ = ["Base", "Business", "Entry", "User"]
