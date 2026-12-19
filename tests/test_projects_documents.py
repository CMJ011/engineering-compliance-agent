# -*- coding: utf-8 -*-
"""项目（私有租户）与私域文档 CRUD：上传/列表/查看/改名/改角色/替换/删除/隔离。"""
import json
import pathlib
import uuid
import unittest

from src.runtime import projects as projects_store
from src.tenancy.registry import create_tenant, delete_tenant, tenant_dir
from src.tenancy.requirements import load_contract_manifest, load_manifest
from src.tenancy.upload import (delete_document, get_document, ingest_upload,
                                list_documents, replace_document,
                                update_document)
from src.v2.search import clear_cache


class ProjectsDocumentsTests(unittest.TestCase):
    def setUp(self):
        self.tid = "t-doc-" + uuid.uuid4().hex[:8]
        self.tid2 = "t-doc2-" + uuid.uuid4().hex[:8]
        create_tenant(self.tid)
        create_tenant(self.tid2)
        clear_cache()

    def tearDown(self):
        clear_cache()
        for tid in (self.tid, self.tid2):
            try:
                delete_tenant(tid)
            except Exception:  # noqa: BLE001
                pass

    def test_project_create_rename_and_list(self):
        rec = projects_store.create_project("实验楼项目")
        pid = rec["id"]
        try:
            self.assertTrue(pid.startswith("proj-"))
            self.assertEqual(rec["name"], "实验楼项目")
            names = {p["id"]: p["name"] for p in projects_store.list_projects()}
            self.assertEqual(names.get(pid), "实验楼项目")
            renamed = projects_store.rename_project(pid, "实验楼修缮项目")
            self.assertEqual(renamed["name"], "实验楼修缮项目")
            with self.assertRaises(ValueError):
                projects_store.create_project("   ")
        finally:
            delete_tenant(pid)

    def test_document_crud_and_roles(self):
        data = "本项目工期为合同签订后 120 天。\n质量要求：主控项目全部合格。".encode("utf-8")
        r = ingest_upload(self.tid, "项目要求.txt", data, document_role="requirement")
        doc_id = r["doc_id"]
        docs = list_documents(self.tid)
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0]["role"], "requirement")
        detail = get_document(self.tid, doc_id)
        self.assertEqual(len(detail["clauses"]), 1)
        self.assertEqual(len(load_manifest(self.tid)), len(detail["clauses"]))
        self.assertIn("120 天", detail["preview"])

        # 改文件名 + 改为合同角色
        upd = update_document(self.tid, doc_id, filename="施工合同.txt", document_role="contract")
        self.assertEqual(upd["filename"], "施工合同.txt")
        self.assertEqual(upd["role"], "contract")
        self.assertEqual(load_manifest(self.tid), {})
        parsed = (tenant_dir(self.tid) / "parsed" / (doc_id.lower() + ".clauses.jsonl")).read_text(encoding="utf-8")
        self.assertIn('"source_type": "client_contract"', parsed)
        self.assertIn("施工合同.txt", parsed)

        # 替换文件内容
        new_data = "修订版：本项目工期为 90 天。".encode("utf-8")
        rep = replace_document(self.tid, doc_id, "施工合同_修订.txt", new_data,
                               document_role="contract")
        docs2 = list_documents(self.tid)
        self.assertEqual(len(docs2), 1)
        self.assertEqual(docs2[0]["filename"], "施工合同_修订.txt")
        self.assertNotEqual(rep["doc_id"], doc_id)
        detail2 = get_document(self.tid, docs2[0]["doc_id"])
        self.assertIn("90 天", detail2["preview"])

        # 合同完整性在最后一个合同删除后失效
        from src.tenancy.requirements import set_contract_completeness
        set_contract_completeness(self.tid, True)
        self.assertTrue(load_contract_manifest(self.tid)["complete"])
        delete_document(self.tid, docs2[0]["doc_id"])
        self.assertEqual(list_documents(self.tid), [])
        self.assertFalse(load_contract_manifest(self.tid)["complete"])
        self.assertFalse((tenant_dir(self.tid) / "parsed" / (docs2[0]["doc_id"].lower() + ".clauses.jsonl")).exists())

    def test_document_isolation_between_projects(self):
        ingest_upload(self.tid, "A合同.txt", "A 项目工期 30 天。".encode("utf-8"),
                      document_role="contract")
        ingest_upload(self.tid2, "B合同.txt", "B 项目工期 60 天。".encode("utf-8"),
                      document_role="reference")
        a = list_documents(self.tid)
        b = list_documents(self.tid2)
        self.assertEqual([d["filename"] for d in a], ["A合同.txt"])
        self.assertEqual([d["filename"] for d in b], ["B合同.txt"])
        self.assertEqual(a[0]["role"], "contract")
        self.assertEqual(b[0]["role"], "reference")
        # 用其他项目 document_id 删除不会生效
        with self.assertRaises(ValueError):
            delete_document(self.tid, b[0]["doc_id"])
        self.assertEqual(len(list_documents(self.tid2)), 1)


if __name__ == "__main__":
    unittest.main()
