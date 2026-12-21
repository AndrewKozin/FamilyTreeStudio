"""Geometry tests for the graph layouts (no Qt)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from familytree_studio.core.viewmodel import GraphModel, PersonCard  # noqa: E402
from familytree_studio.layouts import (  # noqa: E402
    CARD_H,
    CARD_W,
    layout_ancestors,
    layout_descendants,
    layout_hourglass,
)


def make_model(
    refs: list[str],
    parents: dict[str, tuple[str | None, str | None]] | None = None,
    children: dict[str, list[str]] | None = None,
) -> GraphModel:
    cards = {ref: PersonCard(ref=ref, name=ref, initials="X") for ref in refs}
    model = GraphModel(cards=cards)
    for ref in refs:
        model.parents[ref] = (parents or {}).get(ref, (None, None))
        model.children[ref] = list((children or {}).get(ref, []))
    return model


def overlaps(boxes) -> list[tuple[str, str]]:  # noqa: ANN001
    bad = []
    for index, first in enumerate(boxes):
        for second in boxes[index + 1 :]:
            if (
                first.x < second.x + second.width
                and second.x < first.x + first.width
                and first.y < second.y + second.height
                and second.y < first.y + first.height
            ):
                bad.append((first.ref, second.ref))
    return bad


class AncestorLayoutTests(unittest.TestCase):
    def test_three_generations_do_not_overlap(self) -> None:
        model = make_model(
            ["@I1@", "@I2@", "@I3@", "@I4@", "@I5@"],
            parents={
                "@I1@": ("@I2@", "@I3@"),
                "@I2@": ("@I4@", "@I5@"),
                "@I3@": (None, None),
            },
        )
        layout = layout_ancestors(model, "@I1@", depth=2)

        self.assertEqual(len(layout.boxes), 5)
        self.assertEqual(layout.refs().count("@I1@"), 1)
        self.assertEqual(overlaps(layout.boxes), [])

        focus = layout.box_for("@I1@")
        father = layout.box_for("@I2@")
        mother = layout.box_for("@I3@")
        self.assertIsNotNone(focus)
        self.assertLess(father.y, focus.y)
        self.assertLess(mother.y, focus.y)
        self.assertAlmostEqual(focus.center_x, (father.center_x + mother.center_x) / 2, places=3)
        self.assertGreater(layout.width, CARD_W)
        self.assertGreater(layout.height, CARD_H)

    def test_edges_start_at_parent_and_end_at_child(self) -> None:
        model = make_model(
            ["@I1@", "@I2@", "@I3@"],
            parents={"@I1@": ("@I2@", "@I3@")},
        )
        layout = layout_ancestors(model, "@I1@", depth=1)
        focus = layout.box_for("@I1@")
        self.assertEqual(len(layout.edges), 2)
        for edge in layout.edges:
            self.assertAlmostEqual(edge.end[0], focus.center_x, places=3)
            self.assertAlmostEqual(edge.end[1], focus.top, places=3)

    def test_missing_parent_reserves_slot(self) -> None:
        model = make_model(
            ["@I1@", "@I2@"],
            parents={"@I1@": ("@I2@", None)},
        )
        layout = layout_ancestors(model, "@I1@", depth=1)
        self.assertEqual(len(layout.boxes), 2)
        focus = layout.box_for("@I1@")
        father = layout.box_for("@I2@")
        self.assertNotAlmostEqual(focus.center_x, father.center_x)

    def test_cycle_is_safe(self) -> None:
        model = make_model(
            ["@I1@", "@I2@"],
            parents={"@I1@": ("@I2@", None), "@I2@": ("@I1@", None)},
        )
        layout = layout_ancestors(model, "@I1@", depth=4)
        self.assertLessEqual(len(layout.boxes), 2)

    def test_empty_focus(self) -> None:
        model = make_model([])
        layout = layout_ancestors(model, "@I404@", depth=3)
        self.assertEqual(layout.boxes, [])
        self.assertGreater(layout.width, 0)


class DescendantLayoutTests(unittest.TestCase):
    def test_tree_goes_down_and_does_not_overlap(self) -> None:
        model = make_model(
            ["@I1@", "@I2@", "@I3@", "@I4@"],
            children={"@I1@": ["@I2@", "@I3@"], "@I2@": ["@I4@"]},
        )
        layout = layout_descendants(model, "@I1@", depth=2)

        self.assertEqual(len(layout.boxes), 4)
        self.assertEqual(overlaps(layout.boxes), [])

        focus = layout.box_for("@I1@")
        first_child = layout.box_for("@I2@")
        grandchild = layout.box_for("@I4@")
        self.assertGreater(first_child.y, focus.y)
        self.assertGreater(grandchild.y, first_child.y)

    def test_parent_is_centered_over_children(self) -> None:
        model = make_model(
            ["@I1@", "@I2@", "@I3@"],
            children={"@I1@": ["@I2@", "@I3@"]},
        )
        layout = layout_descendants(model, "@I1@", depth=1)
        focus = layout.box_for("@I1@")
        left = layout.box_for("@I2@")
        right = layout.box_for("@I3@")
        self.assertAlmostEqual(focus.center_x, (left.center_x + right.center_x) / 2, places=3)

    def test_depth_limit(self) -> None:
        model = make_model(
            ["@I1@", "@I2@", "@I3@"],
            children={"@I1@": ["@I2@"], "@I2@": ["@I3@"]},
        )
        layout = layout_descendants(model, "@I1@", depth=1)
        self.assertEqual(layout.refs(), ["@I1@", "@I2@"])


class HourglassLayoutTests(unittest.TestCase):
    def test_focus_appears_once_between_both_sides(self) -> None:
        model = make_model(
            ["@I1@", "@I2@", "@I3@", "@I4@"],
            parents={"@I1@": ("@I2@", "@I3@")},
            children={"@I1@": ["@I4@"]},
        )
        layout = layout_hourglass(model, "@I1@", up=1, down=1)

        self.assertEqual(layout.refs().count("@I1@"), 1)
        self.assertEqual(overlaps(layout.boxes), [])

        focus = layout.box_for("@I1@")
        self.assertLess(layout.box_for("@I2@").y, focus.y)
        self.assertLess(layout.box_for("@I3@").y, focus.y)
        self.assertGreater(layout.box_for("@I4@").y, focus.y)

    def test_generation_labels_present(self) -> None:
        model = make_model(
            ["@I1@", "@I2@"],
            parents={"@I1@": ("@I2@", None)},
            children={"@I1@": ["@I2@"]},
        )
        layout = layout_hourglass(model, "@I1@", up=1, down=1)
        names = [label.text for label in layout.labels]
        self.assertIn("Фокус", names)
        self.assertIn("Родители", names)
        self.assertIn("Дети", names)


if __name__ == "__main__":
    unittest.main()

