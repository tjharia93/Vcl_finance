"""Exercise the VAT save API with an isolated Frappe stub, then both books' builders."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load():
    core = module("manual_vat_core", ROOT / "weekpost_core.py")
    frappe = types.ModuleType("frappe")
    frappe._ = lambda s: s
    frappe.whitelist = lambda *a, **k: lambda fn: fn
    def throw(msg, *a, **kw):
        raise ValueError(msg)
    frappe.throw = throw
    frappe.session = types.SimpleNamespace(user="finance@example.test")
    utils = types.ModuleType("frappe.utils")
    utils.cint = lambda x: int(x or 0)
    utils.now_datetime = lambda: "2026-12-31 12:00:00"
    parent = types.ModuleType("vcl_finance.petty_cash")
    parent.weekpost_core = core
    api = types.ModuleType("vcl_finance.petty_cash.api")
    api.PETTY_APPROVERS = {"Accounts Manager"}
    with patch.dict(sys.modules, {"frappe": frappe, "frappe.utils": utils,
                                   "vcl_finance.petty_cash": parent,
                                   "vcl_finance.petty_cash.api": api}):
        vat = module("manual_vat_api", ROOT / "vat.py")
    return core, vat


class Document(types.SimpleNamespace):
    def as_dict(self):
        return vars(self).copy()


class ManualVatSave(unittest.TestCase):
    def setUp(self):
        self.core, self.vat = load()
        self.doc = Document(name="PCE-test", amount=1700, status="Approved",
                            cancelled=0, source_type="Voucher Category", cash_in=0,
                            journal_entry=None, supplier_ref="", etr_received=0,
                            etr_cu_invoice_no="", receipt=None, receipt_etr=None,
                            save=Mock())

    def test_save_without_photo_or_etr_tick_then_build_both_books(self):
        d, c = self.doc, self.core
        result = self.vat._apply(d, "Standard 16%", supplier_ref="INV-001")
        self.assertEqual(result["vat_amount"], 234.48)
        self.assertEqual(d.net_amount, 1465.52)
        self.assertEqual(d.supplier_ref, "INV-001")
        self.assertEqual(d.etr_received, 0)
        self.assertEqual(d.etr_cu_invoice_no, "")
        self.assertIsNone(d.receipt_etr)
        self.assertEqual(d.vat_set_by, "finance@example.test")
        d.save.assert_called_once()
        treatment, net, vat, problem = c.effective_vat(d.as_dict())
        self.assertIsNone(problem)
        self.assertTrue(c.vat_documentation_pending(d.as_dict()))
        line = dict(name=d.name, account="expense", qbo_account="1", gross=d.amount,
                    net=net, vat=vat, treatment=treatment, supplier_ref=d.supplier_ref,
                    subject="test expense")
        erp_rows, totals = c.build_erp_lines([line], "cash", "VAT")
        self.assertEqual(totals["gross"], 1700.0)
        self.assertEqual(totals["debit"], totals["credit"])
        self.assertEqual(next(r["debit"] for r in erp_rows if r["account"] == "VAT"), 234.48)
        qbo = c.build_qbo_lines([line], per_entry=True)[0]
        self.assertEqual(qbo["tax_code"], "3")
        self.assertEqual(qbo["amount"], 1700.0)
        self.assertIn("Receipt INV-001", qbo["description"])

    def test_requires_invoice_reference_not_photo(self):
        with self.assertRaisesRegex(ValueError, "invoice / receipt number"):
            self.vat._apply(self.doc, "Standard 16%")
        self.doc.save.assert_not_called()

    def test_existing_reference_can_be_used(self):
        self.doc.supplier_ref = "INV-002"
        self.vat._apply(self.doc, "Standard 16%")
        self.assertIsNone(self.core.effective_vat(self.doc.as_dict())[3])

    def test_existing_verified_invoice_still_works(self):
        self.doc.etr_received = 1
        self.doc.etr_cu_invoice_no = "1234"
        self.vat._apply(self.doc, "Standard 16%")
        self.assertFalse(self.core.vat_documentation_pending(self.doc.as_dict()))

    def test_posted_and_voided_remain_locked(self):
        self.doc.journal_entry = "JV-test"
        with self.assertRaisesRegex(ValueError, "already in journal"):
            self.vat._apply(self.doc, "Standard 16%", supplier_ref="INV-001")
        self.doc.journal_entry = None
        self.doc.cancelled = 1
        with self.assertRaisesRegex(ValueError, "voided"):
            self.vat._apply(self.doc, "Standard 16%", supplier_ref="INV-001")
        self.doc.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
