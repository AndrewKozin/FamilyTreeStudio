"""Pedigree / descendants / hourglass layouts as pure geometry.

No Qt imports: this module must stay unit-testable on its own. The renderer
only turns boxes and polylines into scene items.

Coordinate system: x grows right, y grows down, origin is the top-left of the
bounding box after normalisation (``Layout.width``/``Layout.height``).
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "CARD_W",
    "CARD_H",
    "H_GAP",
    "ROW_GAP",
    "Box",
    "Edge",
    "GenerationLabel",
    "Layout",
    "layout_ancestors",
    "layout_descendants",
    "layout_hourglass",
]

CARD_W = 232.0
CARD_H = 96.0
H_GAP = 32.0
ROW_GAP = 96.0

_ANCESTOR_LABELS = {
    0: "Фокус",
    1: "Родители",
    2: "Деды",
    3: "Прадеды",
    4: "Прапрадеды",
    5: "5-е поколение",
    6: "6-е поколение",
}
_DESCENDANT_LABELS = {
    1: "Дети",
    2: "Внуки",
    3: "Правнуки",
    4: "Праправнуки",
    5: "5-е поколение вниз",
}


@dataclass(frozen=True, slots=True)
class Box:
    ref: str
    x: float
    y: float
    width: float = CARD_W
    height: float = CARD_H
    generation: int = 0

    @property
    def center_x(self) -> float:
        return self.x + self.width / 2

    @property
    def center_y(self) -> float:
        return self.y + self.height / 2

    @property
    def top(self) -> float:
        return self.y

    @property
    def bottom(self) -> float:
        return self.y + self.height


@dataclass(frozen=True, slots=True)
class Edge:
    """Orthogonal polyline between two cards."""

    points: tuple[tuple[float, float], ...]
    kind: str = "parent"

    @property
    def start(self) -> tuple[float, float]:
        return self.points[0]

    @property
    def end(self) -> tuple[float, float]:
        return self.points[-1]


@dataclass(frozen=True, slots=True)
class GenerationLabel:
    generation: int
    text: str
    y: float


@dataclass(slots=True)
class Layout:
    boxes: list[Box] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    labels: list[GenerationLabel] = field(default_factory=list)
    width: float = 0.0
    height: float = 0.0
    focus: str = ""

    def box_for(self, ref: str) -> Box | None:
        for box in self.boxes:
            if box.ref == ref:
                return box
        return None

    def refs(self) -> list[str]:
        return [box.ref for box in self.boxes]


class _Builder:
    """Accumulates boxes and edges while walking the family graph."""

    def __init__(self, model, card_w: float = CARD_W, card_h: float = CARD_H) -> None:  # noqa: ANN001
        self.model = model
        self.card_w = card_w
        self.card_h = card_h
        self.boxes: list[Box] = []
        self.edges: list[Edge] = []
        self.placed: dict[str, Box] = {}
        self.visiting: set[str] = set()

    def add_box(self, ref: str, center_x: float, y: float, generation: int) -> Box:
        box = Box(
            ref=ref,
            x=center_x - self.card_w / 2,
            y=y,
            width=self.card_w,
            height=self.card_h,
            generation=generation,
        )
        self.boxes.append(box)
        self.placed.setdefault(ref, box)
        return box

    def connect(self, parent: Box, child: Box, gap: float = ROW_GAP) -> None:
        bus_y = parent.bottom + gap / 2
        self.edges.append(
            Edge(
                points=(
                    (parent.center_x, parent.bottom),
                    (parent.center_x, bus_y),
                    (child.center_x, bus_y),
                    (child.center_x, child.top),
                )
            )
        )


def layout_ancestors(model, focus: str, depth: int = 4) -> Layout:  # noqa: ANN001
    """Binary pedigree chart: focus at the bottom, ancestors above it."""
    builder = _Builder(model)
    card_w, card_h = builder.card_w, builder.card_h
    leaf = [0]

    def next_slot() -> float:
        center = leaf[0] * (card_w + H_GAP) + card_w / 2
        leaf[0] += 1
        return center

    def place(ref: str | None, generation: int) -> float:
        y = -generation * (card_h + ROW_GAP)
        if ref is None or generation > depth or not model.card(ref) or ref in builder.visiting:
            return next_slot()

        builder.visiting.add(ref)
        father, mother = model.father(ref), model.mother(ref)
        if generation == depth or (father is None and mother is None):
            center = next_slot()
            builder.add_box(ref, center, y, generation)
        else:
            left = place(father, generation + 1)
            right = place(mother, generation + 1)
            center = (left + right) / 2
            builder.add_box(ref, center, y, generation)
        builder.visiting.discard(ref)
        return center

    place(focus, 0)

    for box in list(builder.boxes):
        for parent_ref in (model.father(box.ref), model.mother(box.ref)):
            parent_box = builder.placed.get(parent_ref) if parent_ref else None
            if parent_box is not None and parent_box.generation > box.generation:
                builder.connect(parent_box, box)

    labels = [
        GenerationLabel(gen, text, -gen * (card_h + ROW_GAP))
        for gen, text in _ANCESTOR_LABELS.items()
        if gen <= depth
    ]
    return _finalise(builder.boxes, builder.edges, labels, focus)


def layout_descendants(model, focus: str, depth: int = 3) -> Layout:  # noqa: ANN001
    """Tree downwards: focus on top, children/grandchildren below."""
    builder = _Builder(model)
    card_w, card_h = builder.card_w, builder.card_h

    def measure(ref: str, generation: int, stack: frozenset[str]) -> float:
        if generation > depth or ref in stack or not model.card(ref):
            return 0.0
        width = card_w
        kids = model.kids(ref)
        if kids and generation < depth:
            inner = frozenset(stack | {ref})
            children_width = 0.0
            counted = 0
            for kid in kids:
                kid_width = measure(kid, generation + 1, inner)
                if kid_width <= 0:
                    continue
                children_width += kid_width + (H_GAP if counted else 0.0)
                counted += 1
            width = max(width, children_width)
        return width

    def place(ref: str, left: float, generation: int, stack: frozenset[str]) -> float:
        width = measure(ref, generation, stack)
        if width <= 0:
            return 0.0
        center = left + width / 2
        builder.add_box(ref, center, generation * (card_h + ROW_GAP), generation)

        inner = frozenset(stack | {ref})
        if generation >= depth:
            return width
        kids = [(kid, measure(kid, generation + 1, inner)) for kid in model.kids(ref)]
        kids = [(kid, kid_width) for kid, kid_width in kids if kid_width > 0]
        if not kids:
            return width

        total = sum(kid_width for _, kid_width in kids) + H_GAP * (len(kids) - 1)
        cursor = center - total / 2
        for kid, kid_width in kids:
            place(kid, cursor, generation + 1, inner)
            cursor += kid_width + H_GAP
        return width

    place(focus, 0.0, 0, frozenset())

    for parent_box in list(builder.placed.values()):
        for kid in model.kids(parent_box.ref):
            kid_box = builder.placed.get(kid)
            if (
                kid_box is not None
                and kid_box is not parent_box
                and kid_box.generation == parent_box.generation + 1
            ):
                builder.connect(parent_box, kid_box)

    labels = [
        GenerationLabel(gen, text, gen * (card_h + ROW_GAP))
        for gen, text in _DESCENDANT_LABELS.items()
        if gen <= depth
    ]
    return _finalise(builder.boxes, builder.edges, labels, focus)



def layout_hourglass(model, focus: str, up: int = 3, down: int = 2) -> Layout:  # noqa: ANN001
    """Ancestors above and descendants below the focus person."""
    top = layout_ancestors(model, focus, up)
    bottom = layout_descendants(model, focus, down)

    focus_top = top.box_for(focus)
    focus_bottom = bottom.box_for(focus)
    dx = (focus_top.center_x - focus_bottom.center_x) if (focus_top and focus_bottom) else 0.0
    # both layouts are already normalised, so align by the focus card, not by origin
    dy = (focus_top.y - focus_bottom.y) if (focus_top and focus_bottom) else 0.0

    boxes = list(top.boxes)
    for box in bottom.boxes:
        if box.ref == focus:
            continue
        boxes.append(Box(box.ref, box.x + dx, box.y + dy, box.width, box.height, box.generation))

    edges = list(top.edges)
    for edge in bottom.edges:
        edges.append(Edge(tuple((x + dx, y + dy) for x, y in edge.points), edge.kind))

    labels = list(top.labels)
    labels += [
        GenerationLabel(label.generation, label.text, label.y + dy)
        for label in bottom.labels
        if label.generation > 0
    ]

    return _finalise(boxes, edges, labels, focus)


def _finalise(
    boxes: list[Box],
    edges: list[Edge],
    labels: list[GenerationLabel],
    focus: str,
) -> Layout:
    if not boxes:
        return Layout(boxes=[], edges=[], labels=[], width=CARD_W, height=CARD_H, focus=focus)

    min_x = min(box.x for box in boxes)
    min_y = min(box.y for box in boxes)
    max_x = max(box.x + box.width for box in boxes)
    max_y = max(box.y + box.height for box in boxes)

    if min_x or min_y:
        boxes = [
            Box(box.ref, box.x - min_x, box.y - min_y, box.width, box.height, box.generation)
            for box in boxes
        ]
        edges = [
            Edge(tuple((x - min_x, y - min_y) for x, y in edge.points), edge.kind)
            for edge in edges
        ]
        labels = [
            GenerationLabel(label.generation, label.text, label.y - min_y) for label in labels
        ]

    return Layout(
        boxes=boxes,
        edges=edges,
        labels=labels,
        width=max_x - min_x,
        height=max_y - min_y,
        focus=focus,
    )

