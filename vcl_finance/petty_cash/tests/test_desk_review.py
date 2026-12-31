"""Focused Desk tests with stubbed Frappe; no live journals or QBO writes."""
import importlib.util
import sys
import types
import unittest
import json
from pathlib import Path
from unittest.mock import patch, Mock


class Error(Exception):
    pass


def load():
    frappe = types.ModuleType("frappe")
    frappe._ = lambda s: s
    frappe.whitelist = lambda *a, **k: lambda fn: fn
    frappe.throw = lambda msg, *a, **k: (_ for _ in ()).throw(Error(msg))
    frappe.db = Mock()
    frappe.get_doc = Mock()
    frappe.clear_cache = Mock()
    utils = types.ModuleType("frappe.utils")
    utils.cint = lambda x: int(x or 0)
    parent = types.ModuleType("vcl_finance.petty_cash")
    parent.review = Mock()
    parent.weekpost = Mock()
    parent.weekpost._retrying = lambda fn: fn
    parent.qbo = Mock()
    parent.post = types.SimpleNamespace(EXCLUDED="excluded")
    with patch.dict(sys.modules, {"frappe": frappe, "frappe.utils": utils, "vcl_finance.petty_cash": parent}):
        spec = importlib.util.spec_from_file_location("desk_review_test", Path(__file__).parents[1] / "desk_review.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    return m


def line(**values):
    data = dict(in_qbo=True, cash_in=0, never_posts=False, state="posted", amount=100,
                qbo_account="123", books={"erp": {"state": "Submitted"}})
    data.update(values)
    return data


class Readiness(unittest.TestCase):
    def setUp(self):
        self.m = load()

    def test_full_submitted_week(self):
        self.assertEqual(self.m.qbo_readiness(dict(status="Approved", lines=[line()])),
                         dict(reasons=[], eligible=1, amount=100))

    def test_partial_week_and_draft(self):
        result = self.m.qbo_readiness(dict(status="Approved", lines=[
            line(), line(books={"erp": None}), line(books={"erp":{"state":"Draft"}})]))
        self.assertIn("2 QuickBooks expense", result["reasons"][0])

    def test_offbook_cash_in_and_excluded_do_not_block(self):
        result = self.m.qbo_readiness(dict(status="Approved", lines=[
            line(), line(in_qbo=False, books={}), line(cash_in=1, books={}), line(state="excluded", books={})]))
        self.assertEqual(result["eligible"], 1)
        self.assertFalse(result["reasons"])

    def test_no_missing_qbo_account_or_unapproved_week(self):
        result = self.m.qbo_readiness(dict(status="Draft", lines=[line(qbo_account=None)]))
        self.assertEqual(len(result["reasons"]), 2)


class Approval(unittest.TestCase):
    def setUp(self):
        self.m = load()
        self.m._checked_week = Mock(return_value={"name":"week"})
        self.m.W._queue_status.return_value = {"name":"queue","payload_hash":"hash",
                                               "approved":False,"pushed":False,"block_reason":None}
        self.m.W._stage.return_value = {"blocked":None}
        self.m.Q.approve_push.return_value = {"approved":True}

    def test_overlap_confirmation_required(self):
        with self.assertRaises(Error):
            self.m.approve_quickbooks("2026-12-19", expected_hash="hash")
        self.m.Q.approve_push.assert_not_called()

    def test_stale_hash_refuses(self):
        with self.assertRaises(Error):
            self.m.approve_quickbooks("2026-12-19", expected_hash="old", overlap_checked=1)
        self.m.W._stage.assert_not_called()

    def test_rebuild_changed_hash_refuses(self):
        q = self.m.W._queue_status.return_value
        self.m.W._queue_status.side_effect = [q, dict(q,payload_hash="changed")]
        with self.assertRaises(Error):
            self.m.approve_quickbooks("2026-12-19", expected_hash="hash", overlap_checked=1)
        self.m.Q.approve_push.assert_not_called()

    def test_unchanged_approved_by_existing_engine(self):
        self.assertEqual(self.m.approve_quickbooks("2026-12-19", expected_hash="hash", overlap_checked=1),
                         {"approved":True})
        self.m.Q.approve_push.assert_called_once_with("queue")

    def test_already_authorized_refuses_restage(self):
        self.m.W._queue_status.return_value["approved"] = True
        with self.assertRaises(Error):
            self.m.stage_quickbooks("2026-12-19")
        self.m.W._stage.assert_not_called()


class Workspace(unittest.TestCase):
    def test_install_preserves_layout_and_is_idempotent(self):
        m = load()
        workspace = Mock()
        workspace.shortcuts = [types.SimpleNamespace(type="DocType", link_to="Journal Entry", label="Journal Entry")]
        old = {"id":"old","type":"shortcut","data":{"shortcut_name":"Journal Entry","col":4}}
        workspace.content = json.dumps([old])
        def append(key, data):
            row = types.SimpleNamespace(**data)
            workspace.shortcuts.append(row)
            return row
        workspace.append.side_effect = append
        m.frappe.db.exists.return_value = True
        m.frappe.get_doc.return_value = workspace
        m.add_accounting_shortcut()
        m.add_accounting_shortcut()
        self.assertEqual(len(workspace.shortcuts), 2)
        self.assertEqual(json.loads(workspace.content)[0], old)
        self.assertEqual(len(json.loads(workspace.content)), 2)
        workspace.save.assert_called_once_with(ignore_permissions=True)


if __name__ == "__main__":
    unittest.main()
