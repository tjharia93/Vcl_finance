"""python3 -m unittest vcl_finance.banking.test_labels  (no bench: frappe and erpnext are stubbed)"""

import copy
import importlib
import sys
import types
import unittest

from vcl_finance.banking import labels

BANK = "Co-OP - VCL"
CHARGES = "5229.3 - Bank Charges - Co-op - VCL"
NAMES = {CHARGES: "Bank Charges - Co-op", "2110 - Creditors - VCL": "Creditors", "1100.1 - Bank of Baroda - VCL": "Bank of Baroda"}


def je(name, rank=2, reference_no=None, amount=6152.5):
    return {"rank": rank, "doctype": "Journal Entry", "name": name, "paid_amount": amount, "reference_no": reference_no,
            "reference_date": None, "party": None, "party_type": None, "posting_date": "2026-01-31", "currency": "KES"}


def pe(name, rank=3, reference_no="2815"):
    return {"rank": rank, "doctype": "Payment Entry", "name": name, "paid_amount": 35959.0, "reference_no": reference_no,
            "reference_date": "2026-01-13", "party": "Orca Deco Limited", "party_type": "Supplier",
            "posting_date": "2026-01-11", "currency": "KES"}


def line(parent, account, party=None):
    return {"parent": parent, "account": account, "party": party}


class JournalLabels(unittest.TestCase):
    def test_bank_charges_journal_shows_the_other_side(self):
        rows = [je("ACC-JV-2026-01181")]
        labels.label_journal_rows(rows, [line("ACC-JV-2026-01181", BANK), line("ACC-JV-2026-01181", CHARGES)], BANK, NAMES, {})
        self.assertEqual(rows[0]["reference_no"], "Bank Charges - Co-op")

    def test_only_reference_no_changes_and_order_and_rank_are_kept(self):
        rows = [pe("ACC-PAY-1", rank=3), je("JV-1", rank=2), pe("ACC-PAY-2", rank=1, reference_no=""), je("JV-2", rank=1)]
        before = copy.deepcopy(rows)
        lines = [line("JV-1", BANK), line("JV-1", CHARGES), line("JV-2", "2110 - Creditors - VCL", "Acme Ltd"), line("JV-2", BANK)]
        out = labels.label_journal_rows(rows, lines, BANK, NAMES, {})
        self.assertIs(out, rows)
        self.assertEqual([r["name"] for r in rows], [r["name"] for r in before])
        for new, old in zip(rows, before):
            changed = {k for k in old if new[k] != old[k]}
            self.assertTrue(changed <= {"reference_no"}, changed)
            if old["doctype"] == "Payment Entry":
                self.assertEqual(new, old)  # payment entries untouched, even with a blank reference
        self.assertEqual(rows[3]["reference_no"], "Acme Ltd")  # a party line shows the party

    def test_a_real_cheque_number_is_kept(self):
        rows = [je("JV-1", reference_no="004512")]
        labels.label_journal_rows(rows, [line("JV-1", CHARGES)], BANK, NAMES, {})
        self.assertEqual(rows[0]["reference_no"], "004512")

    def test_falls_back_to_user_remark_when_only_the_bank_is_on_the_journal(self):
        rows = [je("JV-1")]
        remark = "Co-op 2026-01-31: Co-op bank charges for the month (ledger fee, excise, cheque/EFT/RTGS commissions)"
        labels.label_journal_rows(rows, [line("JV-1", BANK)], BANK, NAMES, {"JV-1": remark})
        self.assertEqual(rows[0]["reference_no"], "Co-op 2026-01-31: Co-op bank charges for the month…")
        self.assertLessEqual(len(rows[0]["reference_no"]), labels.REMARK_CHARS)

    def test_nothing_to_say_leaves_it_blank(self):
        rows = [je("JV-1")]
        labels.label_journal_rows(rows, [line("JV-1", BANK)], BANK, NAMES, {"JV-1": None})
        self.assertIsNone(rows[0]["reference_no"])

    def test_bank_to_bank_transfer_names_the_other_bank(self):
        rows = [je("JV-1")]
        labels.label_journal_rows(rows, [line("JV-1", BANK), line("JV-1", "1100.1 - Bank of Baroda - VCL")], BANK, NAMES, {})
        self.assertEqual(rows[0]["reference_no"], "Bank of Baroda")

    def test_many_accounts_are_deduplicated_and_capped(self):
        lines = [line("JV-1", BANK)] + [line("JV-1", f"52{i} - Expense {i} - VCL") for i in range(5)] + [line("JV-1", "520 - Expense 0 - VCL")]
        self.assertEqual(labels.journal_label(lines, BANK, {}), "Expense 0, Expense 1, Expense 2 +2 more")

    def test_strip_account_fallback(self):
        self.assertEqual(labels.strip_account(CHARGES), "Bank Charges - Co-op")
        self.assertEqual(labels.strip_account("Sundry Expenses - VCL"), "Sundry Expenses")


class Override(unittest.TestCase):
    """The hooked method: calls ERPNext's first with every argument, then labels."""

    def setUp(self):
        self.calls, self.logged = [], []
        frappe = types.ModuleType("frappe")
        frappe.whitelist = lambda *a, **k: (lambda fn: fn)
        frappe.log_error = lambda **k: self.logged.append(k)
        brt = types.ModuleType("brt")
        brt.get_linked_payments = lambda *args: self.calls.append(args) or [pe("ACC-PAY-1"), je("ACC-JV-2026-01181")]
        mods = {"frappe": frappe, "erpnext": types.ModuleType("erpnext"),
                "erpnext.accounts": types.ModuleType("a"), "erpnext.accounts.doctype": types.ModuleType("d"),
                "erpnext.accounts.doctype.bank_reconciliation_tool": types.ModuleType("b")}
        mods["erpnext.accounts.doctype.bank_reconciliation_tool"].bank_reconciliation_tool = brt
        mods["erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool"] = brt
        self._saved = {k: sys.modules.get(k) for k in [*mods, "vcl_finance.banking.overrides"]}
        sys.modules.update(mods)
        sys.modules.pop("vcl_finance.banking.overrides", None)
        self.overrides = importlib.import_module("vcl_finance.banking.overrides")

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    def test_labels_after_erpnext_ranked(self):
        self.overrides.fetch_journal_context = lambda bt, names: (
            [line("ACC-JV-2026-01181", BANK), line("ACC-JV-2026-01181", CHARGES)], BANK, NAMES, {})
        rows = self.overrides.get_linked_payments("ACC-BTN-1", '["journal_entry"]', "2026-01-01", "2026-01-31", 0, None, None)
        self.assertEqual(self.calls, [("ACC-BTN-1", '["journal_entry"]', "2026-01-01", "2026-01-31", 0, None, None)])
        self.assertEqual([r["name"] for r in rows], ["ACC-PAY-1", "ACC-JV-2026-01181"])
        self.assertEqual(rows[0]["reference_no"], "2815")
        self.assertEqual(rows[1]["reference_no"], "Bank Charges - Co-op")

    def test_a_labelling_failure_returns_erpnext_rows_unchanged(self):
        def boom(bt, names):
            raise RuntimeError("db down")
        self.overrides.fetch_journal_context = boom
        rows = self.overrides.get_linked_payments("ACC-BTN-1")
        self.assertEqual(rows, [pe("ACC-PAY-1"), je("ACC-JV-2026-01181")])
        self.assertEqual(len(self.logged), 1)


if __name__ == "__main__":
    unittest.main()
