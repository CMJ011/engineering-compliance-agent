# -*- coding: utf-8 -*-
"""V2 Phase 1：租户骨架 + schema v2 回填 + load_corpus(tenant_id) 强制过滤（T 组测试）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline  # noqa: E402
from src.retrieval import bm25  # noqa: E402
from src.retrieval.bm25 import load_corpus, load_support_corpus  # noqa: E402
from src.tenancy.registry import (create_tenant, delete_tenant, list_tenants,  # noqa: E402
                                  tenant_dir, tenant_paths, validate_tenant_id)

T_A = "t-test-a"
T_B = "t-test-b"


def _sample(tid, cid=None, source_type="client_standard", tenant_field=None):
    return {
        "chunk_id": cid or ("%s#DBJ15#1.0.1" % tid),
        "doc_id": "DBJ15", "doc_version": "2023", "doc_title": "广东省标准示例（synthetic）",
        "clause_no": "1.0.1", "title": "示例", "text": "示例地方标准条文：混凝土强度等级不应低于 C30。",
        "tenant_id": tenant_field if tenant_field is not None else tid,
        "source_type": source_type, "binding_status": "recommended",
        "authority_level": "local_standard", "jurisdiction": "CN-GD", "version": "2023",
        "status": "in_force", "effective_from": "2023-01-01", "effective_to": None,
        "mandatory": False, "contract_included": False, "verification_status": "unverified",
        "issuer": "广东省住房和城乡建设厅", "scope": "广东省·房屋建筑",
        "requirement_key": None, "strictness": None,
        "duplicate_of": None, "duplicate_status": "original",
    }


def _write_tenant(tid, rows, fname="sample.clauses.jsonl"):
    paths = create_tenant(tid)
    with (paths["parsed"] / fname).open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _cleanup(tid):
    try:
        delete_tenant(tid)
    except Exception:  # noqa: BLE001
        pass


class TestTenantRegistry(unittest.TestCase):
    def test_validate_tenant_id(self):
        for ok in ("acme", "t-01", "a_b", "tenant1"):
            self.assertEqual(validate_tenant_id(ok), ok)
        for bad in ("ACME", "../x", "a/b", "", "a b", "x" * 33, "acme\n", "a.b"):
            with self.assertRaises(ValueError, msg=bad):
                validate_tenant_id(bad, allow_platform=False)
        # platform 仅允许作为平台库标识，不能作为私有租户目录
        self.assertEqual(validate_tenant_id("platform", allow_platform=True), "platform")
        with self.assertRaises(ValueError):
            validate_tenant_id("platform", allow_platform=False)
        with self.assertRaises(ValueError):
            tenant_dir("platform")
        with self.assertRaises(ValueError):
            tenant_dir("../evil")

    def test_paths_inside_tenants_root(self):
        p = tenant_paths(T_A)
        root = pathlib.Path(ROOT / "tenants").resolve()
        for k in ("base", "raw", "parsed", "index", "logs"):
            self.assertIn(root, pathlib.Path(p[k]).resolve().parents, k)
        decisions_root = pathlib.Path(ROOT / "data" / "runtime" / "decisions").resolve()
        self.assertIn(decisions_root, pathlib.Path(p["decisions"]).resolve().parents)
        self.assertNotIn(T_A, list_tenants())  # 尚未创建


class TestLoadersRequireTenant(unittest.TestCase):
    def test_tenant_id_is_required(self):
        with self.assertRaises(TypeError):
            load_corpus()  # noqa
        with self.assertRaises(TypeError):
            load_support_corpus()  # noqa

    def test_platform_corpus_fields(self):
        docs = load_corpus("platform")
        self.assertEqual(len(docs), 538)
        sup = load_support_corpus("platform")
        self.assertTrue(all(c["tenant_id"] == "platform" for c in sup))
        for c in sup:
            self.assertFalse(str(c.get("source_type", "")).startswith("client_"), c["chunk_id"])
            for k in ("tenant_id", "version", "mandatory", "contract_included", "verification_status",
                      "binding_status", "issuer", "scope", "jurisdiction",
                      "requirement_key", "strictness", "duplicate_of", "duplicate_status",
                      "client_requirement", "requirement_source", "requirement_id",
                      "issued_by", "issued_at", "written"):
                self.assertIn(k, c, "%s missing %s" % (c["chunk_id"], k))
            self.assertIs(c["client_requirement"], False, c["chunk_id"])
            self.assertIsNone(c["requirement_source"], c["chunk_id"])
            self.assertIn(c["binding_status"], ("mandatory", "recommended", "template", "client_binding"))
            self.assertIn(c["verification_status"], ("verified", "unverified", "manual_review"))
            self.assertIn(c["duplicate_status"], ("original", "duplicate", "unknown"))
            self.assertTrue(c["issuer"])
            self.assertTrue(c["scope"])
            self.assertTrue(c["version"])
        # 关键口径：GB55032 强制条文 mandatory=True；GF 13 条 verified
        by = {c["chunk_id"]: c for c in sup}
        self.assertTrue(by["GB55032-2022#4.2.2"]["mandatory"])
        self.assertEqual(by["GB50300-2013#5.0.8"]["binding_status"], "recommended")
        self.assertEqual(by["GF-2017-0201#通用#1.5"]["verification_status"], "verified")
        self.assertEqual(sum(1 for c in sup if c["verification_status"] == "verified"
                             and c["doc_id"] == "GF2017"), 13)


class TestTenantIsolation(unittest.TestCase):
    def tearDown(self):
        for t in (T_A, T_B):
            _cleanup(t)

    def test_isolated_from_other_tenants_and_platform(self):
        _write_tenant(T_A, [_sample(T_A)])
        _write_tenant(T_B, [_sample(T_B)])
        a = load_corpus(T_A)
        b = load_corpus(T_B)
        self.assertEqual([c["chunk_id"] for c in a], [T_A + "#DBJ15#1.0.1"])
        self.assertEqual([c["chunk_id"] for c in b], [T_B + "#DBJ15#1.0.1"])
        self.assertTrue(all(c["tenant_id"] == T_A for c in a))
        self.assertEqual(len(load_corpus("platform")), 538)
        self.assertNotIn(T_A + "#DBJ15#1.0.1", {c["chunk_id"] for c in load_corpus("platform")})
        self.assertNotIn(T_A + "#DBJ15#1.0.1", {c["chunk_id"] for c in b})
        # 不存在的租户 → 空
        self.assertEqual(load_corpus("t-not-exist"), [])

    def test_private_loader_rejects_foreign_chunk(self):
        _write_tenant(T_A, [_sample(T_A, tenant_field=T_B)])
        with self.assertRaises(ValueError):
            load_corpus(T_A)

    def test_private_loader_rejects_non_client_source_type(self):
        _write_tenant(T_A, [_sample(T_A, source_type="standard")])
        with self.assertRaises(ValueError):
            load_corpus(T_A)

    def test_platform_loader_rejects_foreign_or_client_chunk(self):
        tmp = pathlib.Path(ROOT / "tenants" / "_tmp_check.jsonl")
        tmp.parent.mkdir(parents=True, exist_ok=True)
        try:
            tmp.write_text(json.dumps(_sample(T_A), ensure_ascii=False) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                bm25._read_jsonl([tmp], "platform")
            c = _sample("platform", source_type="client_standard")
            tmp.write_text(json.dumps(c, ensure_ascii=False) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                bm25._read_jsonl([tmp], "platform")
        finally:
            if tmp.exists():
                tmp.unlink()

    def test_delete_tenant_makes_it_unsearchable(self):
        _write_tenant(T_A, [_sample(T_A)])
        (tenant_paths(T_A)["decisions"] / "2026-12-14.jsonl").write_text("{}\n", encoding="utf-8")
        self.assertEqual(len(load_corpus(T_A)), 1)
        removed = delete_tenant(T_A)
        self.assertTrue(removed)
        self.assertFalse(pathlib.Path(tenant_paths(T_A)["base"]).exists())
        self.assertEqual(load_corpus(T_A), [])
        self.assertNotIn(T_A, list_tenants())

    def test_pipeline_tenant_isolation(self):
        _write_tenant(T_A, [_sample(T_A)])
        p = Pipeline(tenant_id=T_A)
        self.assertEqual(len(p.docs), 1)
        self.assertTrue(all(c["tenant_id"] == T_A for c in p.docs))
        with self.assertRaises(ValueError):
            Pipeline(tenant_id="bad id")

    def test_gitignore_covers_tenants_and_runtime(self):
        lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("tenants/", lines)
        self.assertIn("data/runtime/", lines)


if __name__ == "__main__":
    unittest.main()
