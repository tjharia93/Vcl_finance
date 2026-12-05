"""Override of ERPNext's get_linked_payments for the /banking page (wired in hooks.py).

Calls ERPNext's own method first, unchanged: it does the permission checks (Bank Transaction
read, then each voucher's read), the matching and the ranking. Only then are labels put on
Journal Entry rows with a blank Reference No (see labels.py). So the rank, order and amounts
the page receives are exactly ERPNext's. If labelling fails for any reason the rows go back
unlabelled and the error is logged; the match list never breaks because of this.
"""

from datetime import date

import frappe
from erpnext.accounts.doctype.bank_reconciliation_tool import bank_reconciliation_tool as brt

from vcl_finance.banking.labels import label_journal_rows, unlabelled_journals


@frappe.whitelist()
def get_linked_payments(
    bank_transaction_name: str | int,
    document_types: str | list[str] | None = None,
    from_date: str | date | None = None,
    to_date: str | date | None = None,
    filter_by_reference_date: bool | None = None,
    from_reference_date: str | date | None = None,
    to_reference_date: str | date | None = None,
):
    vouchers = brt.get_linked_payments(
        bank_transaction_name,
        document_types,
        from_date,
        to_date,
        filter_by_reference_date,
        from_reference_date,
        to_reference_date,
    )
    try:
        add_journal_labels(bank_transaction_name, vouchers)
    except Exception:
        frappe.log_error(title="vcl_finance: /banking journal label failed")
    return vouchers


def add_journal_labels(bank_transaction_name, vouchers):
    names = unlabelled_journals(vouchers)
    if not names:
        return vouchers
    je_lines, bank_account, account_names, remarks = fetch_journal_context(bank_transaction_name, names)
    return label_journal_rows(vouchers, je_lines, bank_account, account_names, remarks)


def fetch_journal_context(bank_transaction_name, names):
    """Read-only: the journals' lines, the bank's GL account, account names, user remarks."""
    bank_account = frappe.db.get_value(
        "Bank Account", frappe.db.get_value("Bank Transaction", bank_transaction_name, "bank_account"), "account"
    )
    jea = frappe.qb.DocType("Journal Entry Account")
    je_lines = (
        frappe.qb.from_(jea)
        .select(jea.parent, jea.account, jea.party, jea.idx)
        .where(jea.parenttype == "Journal Entry")
        .where(jea.parent.isin(names))
        .orderby(jea.parent)
        .orderby(jea.idx)
        .run(as_dict=True)
    )
    accounts = sorted({line.account for line in je_lines if line.account})
    account_names = (
        dict(frappe.get_all("Account", filters={"name": ["in", accounts]}, fields=["name", "account_name"], as_list=True))
        if accounts
        else {}
    )
    remarks = dict(
        frappe.get_all("Journal Entry", filters={"name": ["in", names]}, fields=["name", "user_remark"], as_list=True)
    )
    return je_lines, bank_account, account_names, remarks
