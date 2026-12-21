"""FamilyTree Studio — desktop GEDCOM studio.

Package layout:
    core     - document model, names, dates, validation, statistics (no Qt)
    layouts  - pure geometry for the family graph (no Qt)
    ui       - PySide6 widgets, scene, theme
    cli      - headless commands
"""

from .version import __version__

__all__ = ["__version__"]
