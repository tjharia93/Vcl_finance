"""Give the Cash tin its own ledger account (agreed with Tanuj 09/12/2026).

Until now the tin's spend was credited to ``1110 - Cash - VCL``, which is also where
sales cash is received (1,179 Payment Entries in 2026, balance about KES 48m). The tin
could never be read off the ledger or checked against its count.

This creates ``Petty Cash - Cash Float - VCL`` beside 1110 (same parent, type Cash).
It does NOT move any money. The opening balance (the tin's count at the cut-over) is one
journal Finance books by hand: Dr Petty Cash - Cash Float / Cr where the cash sits now.
Idempotent: does nothing when the account already exists.
"""

import frappe

COMPANY = "Vimit Converters Limited"
NAME = "Petty Cash - Cash Float"
SIBLING = "1110 - Cash - VCL"


def execute():
    if not frappe.db.exists("Company", COMPANY) or not frappe.db.exists("Account", SIBLING):
        return
    abbr = frappe.db.get_value("Company", COMPANY, "abbr")
    if frappe.db.exists("Account", f"{NAME} - {abbr}"):
        return
    sib = frappe.db.get_value("Account", SIBLING, ["parent_account", "account_currency"], as_dict=True)
    acc = frappe.get_doc({
        "doctype": "Account",
        "account_name": NAME,
        "company": COMPANY,
        "parent_account": sib.parent_account,
        "account_type": "Cash",
        "account_currency": sib.account_currency,
        "is_group": 0,
    })
    acc.flags.ignore_permissions = True
    acc.insert()
