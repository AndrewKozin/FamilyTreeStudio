"""View models consumed by the graph layout and rendering (no Qt here)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .media import index_local_photos, thumb_path

__all__ = ["PersonCard", "GraphModel", "build_cards"]


@dataclass(slots=True)
class PersonCard:
    """Everything a card needs, pre-computed once per document change."""

    ref: str
    name: str = ""
    initials: str = "?"
    sex: str = ""
    lifespan: str = ""
    place: str = ""
    has_media: bool = False
    issues: int = 0
    photo: str = ""


@dataclass(slots=True)
class GraphModel:
    """Persons plus the relation index used for layout."""

    cards: dict[str, PersonCard] = field(default_factory=dict)
    parents: dict[str, tuple[str | None, str | None]] = field(default_factory=dict)
    children: dict[str, list[str]] = field(default_factory=dict)
    spouses: dict[str, list[str]] = field(default_factory=dict)

    def card(self, ref: str) -> PersonCard | None:
        return self.cards.get(ref)

    def father(self, ref: str) -> str | None:
        return self.parents.get(ref, (None, None))[0]

    def mother(self, ref: str) -> str | None:
        return self.parents.get(ref, (None, None))[1]

    def kids(self, ref: str) -> list[str]:
        return self.children.get(ref, [])


def build_cards(
    document,  # noqa: ANN001
    issue_counts: dict[str, int] | None = None,
    cache_dir: Path | str | None = None,
    local_dirs: list[Path | str] | None = None,
    local_index: dict[str, Path] | None = None,
) -> GraphModel:
    """Snapshot the document into plain dataclasses."""
    issue_counts = issue_counts or {}
    model = GraphModel()
    if local_index is None and local_dirs:
        local_index = index_local_photos(local_dirs)

    for ref in document.individuals():
        name = document.name_of(ref)
        media_lines = document.media(ref)
        photo = thumb_path(document, ref, cache_dir, local_index) if media_lines else None
        model.cards[ref] = PersonCard(
            ref=ref,
            name=name.display or ref,
            initials=name.initials,
            sex=document.sex_of(ref),
            lifespan=document.lifespan(ref),
            place=document.event_place(ref, "BIRT"),
            has_media=bool(media_lines),
            issues=issue_counts.get(ref, 0),
            photo=str(photo) if photo else "",
        )
        model.parents[ref] = document.parents(ref)
        model.children[ref] = document.children(ref)
        model.spouses[ref] = document.spouses(ref)

    return model
