# -*- coding: utf-8 -*-
"""V2 P1 修订：R0-4 可采性语义（来源权威性 vs 文本核验状态）+ source_type 持久化。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.adjudicate.admissibility import admissibility  # noqa: E402
from src.retrieval.bm25 import load_support_corpus  # noqa: E402


class TestAdmissibilitySemantics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sup = {c["chunk_id"]: c for c in load_support_corpus("platform")}

    def test_gb55032_mandatory_floor_not_filtered_by_unverified(self):
        c = self.sup["GB55032-2022#4.2.2"]
        self.assertEqual(c["verification_status"], "unverified")
        self.assertEqual(c["authority_level"], "mandatory_engineering_code")
        r = admissibility(c)
        self.assertTrue(r["admissible"])
        self.assertEqual(r["reasons"], [])
        self.assertIn("platform_unverified_text", r["warnings"])

    def test_all_mandatory_floor_chunks_admissible(self):
        mand = [c for c in self.sup.values()
                if c.get("authority_level") == "mandatory_engineering_code"]
        self.assertGreaterEqual(len(mand), 68)
        for c in mand:
            r = admissibility(c)
            self.assertTrue(r["admissible"], c["chunk_id"])
            self.assertNotIn("manual_review", r["reasons"])

    def test_mandatory_floor_unverified_is_warning_only(self):
        """护栏：unverified 只是质量警告，任何情况下不得据此排除平台强制底线。"""
        base = dict(self.sup["GB55032-2022#4.2.2"])
        for vs in ("unverified", None, "verified"):
            r = admissibility(dict(base, verification_status=vs))
            self.assertTrue(r["admissible"], vs)
            self.assertEqual(r["reasons"], [], vs)
        self.assertIn("platform_unverified_text",
                      admissibility(dict(base, verification_status="unverified"))["warnings"])
        self.assertIn("mandatory_floor_unverified",
                      admissibility(dict(base, verification_status=None))["warnings"])
        self.assertEqual(admissibility(dict(base, verification_status="verified"))["warnings"],
                         [])

    def test_mandatory_floor_not_in_force_still_excluded(self):
        c = dict(self.sup["GB55032-2022#4.2.2"], status="abolished")
        self.assertFalse(admissibility(c)["admissible"])

    def test_manual_review_blocked(self):
        c = dict(self.sup["GB50300-2013#5.0.1"], verification_status="manual_review")
        r = admissibility(c)
        self.assertFalse(r["admissible"])
        self.assertEqual(r["reasons"], ["manual_review"])
        # 客户上传 manual_review 同样阻断
        c2 = dict(c, tenant_id="acme", source_type="client_standard", client_requirement=True)
        self.assertFalse(admissibility(c2)["admissible"])

    def test_client_unverified_allowed_with_warning(self):
        c = {
            "chunk_id": "acme#Q#1", "tenant_id": "acme", "source_type": "client_standard",
            "authority_level": "enterprise_standard", "status": "in_force",
            "verification_status": "unverified", "client_requirement": True,
            "requirement_id": "CR-2026-001", "written": True,
        }
        r = admissibility(c)
        self.assertTrue(r["admissible"])
        self.assertIn("client_unverified_source", r["warnings"])
        self.assertIn("client_requirement_unverified", r["warnings"])

    def test_client_verified_no_warning(self):
        c = {"chunk_id": "acme#Q#2", "tenant_id": "acme", "source_type": "client_standard",
             "authority_level": "enterprise_standard", "status": "in_force",
             "verification_status": "verified", "client_requirement": True}
        r = admissibility(c)
        self.assertTrue(r["admissible"])
        self.assertEqual(r["warnings"], [])

    def test_not_in_force_excluded(self):
        for st in ("superseded", "abolished", "draft"):
            c = {"chunk_id": "x", "tenant_id": "platform", "source_type": "standard",
                 "status": st, "verification_status": "verified"}
            r = admissibility(c)
            self.assertFalse(r["admissible"], st)
            self.assertTrue(any(x.startswith("not_in_force:") for x in r["reasons"]), st)


class TestSchemaMetadataPersisted(unittest.TestCase):
    def test_source_type_persisted_in_jsonl(self):
        for fname, expect in (("GB50300-2013.clauses.jsonl", "standard"),
                              ("GB55032-2022.clauses.jsonl", "standard"),
                              ("GF-2017-0201.clauses.jsonl", "contract_template")):
            rows = [json.loads(l) for l in
                    (ROOT / "data" / "parsed" / fname).read_text(encoding="utf-8").splitlines()
                    if l.strip()]
            self.assertTrue(rows)
            for r in rows:
                self.assertEqual(r.get("source_type"), expect, r.get("chunk_id"))

    def test_platform_chunks_all_have_source_type(self):
        sup = load_support_corpus("platform")
        for c in sup:
            self.assertIn(c.get("source_type"), ("standard", "contract_template"), c["chunk_id"])

    def test_verification_semantics_fields(self):
        sup = {c["chunk_id"]: c for c in load_support_corpus("platform")}
        for c in sup.values():
            self.assertIn(c.get("official_verified"), (True, False), c["chunk_id"])
            self.assertTrue(c.get("verification_scope"), c["chunk_id"])
        gb = sup["GB50300-2013#5.0.1"]
        self.assertEqual(gb["verification_status"], "verified")
        self.assertIs(gb["official_verified"], False)   # verified ≠ 逐条对照官方发布版面
        self.assertEqual(gb["verification_scope"], "official_pdf_ocr_fixed_self_check")
        g5 = sup["GB55032-2022#4.2.2"]
        self.assertEqual(g5["verification_status"], "unverified")
        self.assertEqual(g5["verification_scope"], "third_party_html_jianbiaoku")
        gf = sup["GF-2017-0201#通用#1.5"]
        self.assertIs(gf["official_verified"], True)
        self.assertEqual(gf["verification_scope"], "samr_official_sample_check")
        gf_other = sup["GF-2017-0201#通用#2.1"]
        self.assertEqual(gf_other["verification_status"], "unverified")
        self.assertEqual(gf_other["verification_scope"], "none")


if __name__ == "__main__":
    unittest.main()
