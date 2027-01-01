"""Repair engine tests: only safe, deterministic fixes are offered/applied."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:  # pragma: no cover - depends on the environment
    import fastgedcom  # noqa: F401

    from familytree_studio.core.document import GedcomDocument  # noqa: E402
    from familytree_studio.core.repair import (  # noqa: E402
        Repair,
        apply_repair,
        apply_repairs,
        plan_repairs,
    )
    from familytree_studio.core.validation import validate  # noqa: E402

    HAS_FASTGEDCOM = True
except Exception:  # noqa: BLE001
    HAS_FASTGEDCOM = False
    GedcomDocument = None  # type: ignore[assignment,misc]
    Repair = apply_repair = apply_repairs = plan_repairs = validate = None  # type: ignore

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mini.ged"


@unittest.skipUnless(HAS_FASTGEDCOM, "fastgedcom не установлен (см. install-protocol)")
class RepairTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="FamilyTree Studio-repair-"))
        self.path = self.tmp / "mini.ged"
        shutil.copy2(FIXTURE, self.path)
        self.doc = GedcomDocument.load(self.path)
        self.source = FIXTURE.read_text(encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _from_text(self, text: str, name: str = "variant.ged"):  # noqa: ANN202
        return GedcomDocument.from_text(text, path=self.tmp / name)

    def _codes(self, document) -> set[str]:  # noqa: ANN001
        return {issue.code for issue in validate(document)}

    # -- planning ----------------------------------------------------------

    def test_fixture_has_no_unsafe_repairs(self) -> None:
        """F3 has children only: deleting it would lose their FAMC — not offered."""
        repairs = plan_repairs(self.doc)
        self.assertEqual([repair for repair in repairs if repair.key == "empty_family"], [])
        # В фикстуре @I7@ без пола и без семьи: пол не выдумывается.
        self.assertNotIn(
            "@I7@", [repair.ref for repair in repairs if repair.key == "sex_from_role"]
        )

    def test_dangling_pointer_is_planned(self) -> None:
        doc = self._from_text(self.source.replace("1 FAMS @F1@", "1 FAMS @F99@", 1))
        repairs = [repair for repair in plan_repairs(doc) if repair.key == "dangling"]
        self.assertEqual(len(repairs), 1)
        self.assertEqual(repairs[0].ref, "@I1@")
        self.assertEqual(repairs[0].tag, "FAMS")
        self.assertEqual(repairs[0].value, "@F99@")
        self.assertEqual(repairs[0].issue_code, "DANGLING_REF")

    def test_missing_famc_is_planned(self) -> None:
        doc = self._from_text(self.source.replace("1 FAMC @F1@\n1 FAMS @F4@", "1 FAMS @F4@"))
        repairs = [repair for repair in plan_repairs(doc) if repair.key == "famc_backlink"]
        self.assertEqual([(repair.ref, repair.value) for repair in repairs], [("@I3@", "@F1@")])

    def test_missing_chil_is_planned(self) -> None:
        doc = self._from_text(self.source.replace("1 CHIL @I3@\n1 CHIL @I4@", "1 CHIL @I4@"))
        repairs = [repair for repair in plan_repairs(doc) if repair.key == "chil_backlink"]
        self.assertEqual([(repair.ref, repair.value) for repair in repairs], [("@F1@", "@I3@")])

    def test_missing_spouse_role_is_planned(self) -> None:
        doc = self._from_text(self.source.replace("1 HUSB @I1@\n1 WIFE @I2@", "1 WIFE @I2@"))
        repairs = [repair for repair in plan_repairs(doc) if repair.key == "fams_role"]
        self.assertEqual(
            [(repair.ref, repair.value, repair.tag) for repair in repairs],
            [("@I1@", "@F1@", "HUSB")],
        )

    def test_sex_is_derived_from_family_role(self) -> None:
        doc = self._from_text(
            self.source.replace(
                "1 SEX M\n1 BIRT\n2 DATE 8 JUL 1967", "1 BIRT\n2 DATE 8 JUL 1967"
            )
        )
        repairs = [repair for repair in plan_repairs(doc) if repair.key == "sex_from_role"]
        self.assertEqual([(repair.ref, repair.value) for repair in repairs], [("@I1@", "M")])

    def test_family_with_marriage_is_preserved(self) -> None:
        doc = self._from_text(self.source.replace("0 TRLR", "0 @F9@ FAM\n0 TRLR"))
        repair = next(r for r in plan_repairs(doc) if r.key == "empty_family")
        doc.set_event("@F9@", "MARR", date="1900")
        self.assertNotIn(repair, plan_repairs(doc))
        self.assertFalse(apply_repair(doc, repair))
        self.assertEqual(doc.event_date("@F9@", "MARR"), "1900")

    def test_empty_family_is_planned(self) -> None:
        doc = self._from_text(self.source.replace("0 TRLR", "0 @F9@ FAM\n0 TRLR"))
        repairs = [repair for repair in plan_repairs(doc) if repair.key == "empty_family"]
        self.assertEqual([repair.ref for repair in repairs], ["@F9@"])

    # -- applying ----------------------------------------------------------

    def test_dangling_pointer_is_removed(self) -> None:
        doc = self._from_text(self.source.replace("1 FAMS @F1@", "1 FAMS @F99@", 1))
        with doc.edit("repair"):
            applied = apply_repairs(doc, plan_repairs(doc))

        self.assertEqual(applied, 1)
        self.assertNotIn("@F99@", doc.to_text())
        self.assertNotIn("DANGLING_REF", self._codes(doc))

    def test_missing_famc_is_added(self) -> None:
        doc = self._from_text(self.source.replace("1 FAMC @F1@\n1 FAMS @F4@", "1 FAMS @F4@"))
        with doc.edit("repair"):
            apply_repairs(doc, plan_repairs(doc))
        self.assertTrue(doc.has_pointer(doc.record("@I3@"), "FAMC", "@F1@"))

    def test_missing_chil_is_added(self) -> None:
        doc = self._from_text(self.source.replace("1 CHIL @I3@\n1 CHIL @I4@", "1 CHIL @I4@"))
        with doc.edit("repair"):
            apply_repairs(doc, plan_repairs(doc))
        self.assertTrue(doc.has_pointer(doc.record("@F1@"), "CHIL", "@I3@"))

    def test_missing_spouse_role_is_added(self) -> None:
        doc = self._from_text(self.source.replace("1 HUSB @I1@\n1 WIFE @I2@", "1 WIFE @I2@"))
        with doc.edit("repair"):
            apply_repairs(doc, plan_repairs(doc))
        self.assertTrue(doc.has_pointer(doc.record("@F1@"), "HUSB", "@I1@"))

    def test_sex_is_applied(self) -> None:
        doc = self._from_text(
            self.source.replace(
                "1 SEX M\n1 BIRT\n2 DATE 8 JUL 1967", "1 BIRT\n2 DATE 8 JUL 1967"
            )
        )
        with doc.edit("repair"):
            apply_repairs(doc, plan_repairs(doc))
        self.assertEqual(doc.sex_of("@I1@"), "M")

    def test_empty_family_is_deleted(self) -> None:
        doc = self._from_text(self.source.replace("0 TRLR", "0 @F9@ FAM\n0 TRLR"))
        repairs = [repair for repair in plan_repairs(doc) if repair.ref == "@F9@"]

        with doc.edit("repair"):
            self.assertEqual(apply_repairs(doc, repairs), 1)
        self.assertIsNone(doc.record("@F9@"))
        remaining = [
            issue.ref for issue in validate(doc) if issue.code == "EMPTY_FAMILY"
        ]
        self.assertNotIn("@F9@", remaining)  # F3 «только с детьми» остаётся как есть

        # Повторное применение ничего не ломает.
        with doc.edit("repair"):
            self.assertEqual(apply_repairs(doc, repairs), 0)

    def test_repairs_are_undoable(self) -> None:
        doc = self._from_text(self.source.replace("1 FAMS @F1@", "1 FAMS @F99@", 1))
        with doc.edit("repair"):
            apply_repairs(doc, plan_repairs(doc))
        self.assertNotIn("@F99@", doc.to_text())

        self.assertTrue(doc.undo())
        self.assertIn("1 FAMS @F99@", doc.to_text())

    def test_unknown_repair_key_is_ignored(self) -> None:
        self.assertFalse(apply_repair(self.doc, Repair("nope", "@I1@", "нет такого")))


if __name__ == "__main__":
    unittest.main()
