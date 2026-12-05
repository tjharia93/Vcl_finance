"""Labels for journal suggestions on ERPNext's /banking page. No frappe import: tested bare.

The /banking "Match or Create" card shows a voucher's `reference_no` under its amount and
dates. For a Journal Entry that is `cheque_no`, which VCL's journals leave blank, so the card
says nothing about what the journal is. `label_journal_rows` fills the blank with the
journal's other side: "Bank Charges - Co-op" for ACC-JV-2026-01181.

It only writes `reference_no` on Journal Entry rows that have none. It never reorders the
list or touches `rank`, `paid_amount` or any other field: ranking is done in SQL before the
rows reach this code, and reconciling sends only doctype, name and amount.
"""

import re

MAX_ACCOUNTS = 3
MAX_LABEL = 80
REMARK_WORDS = 8
REMARK_CHARS = 60

_NUMBER_PREFIX = re.compile(r"^\d[\d.]*\s+-\s+")


def strip_account(name):
    """'5229.3 - Bank Charges - Co-op - VCL' -> 'Bank Charges - Co-op'.

    Only a fallback: the caller passes Account.account_name, which is already this.
    """
    text = _NUMBER_PREFIX.sub("", (name or "").strip())
    if " - " in text:
        text = text.rsplit(" - ", 1)[0]
    return text.strip()


def _clip(text, limit):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def remark_label(remark):
    words = " ".join((remark or "").split()).split(" ")
    text = " ".join(words[:REMARK_WORDS])
    if len(words) > REMARK_WORDS:
        text += "…"
    return _clip(text, REMARK_CHARS)


def journal_label(lines, bank_account, account_names, remark=None):
    """Label for one journal.

    lines: its Journal Entry Account rows in idx order, dicts with account and party.
    The bank account being reconciled is skipped; a row with a party shows the party
    (a creditors line says more as "Acme Ltd" than as "Creditors"). Falls back to the
    first words of user_remark when the journal has no other side.
    """
    parts, seen = [], set()
    for line in lines:
        account = line.get("account")
        if not account or account == bank_account:
            continue
        text = (line.get("party") or "").strip() or account_names.get(account) or strip_account(account)
        if text and text.lower() not in seen:
            seen.add(text.lower())
            parts.append(text)
    if parts:
        label = ", ".join(parts[:MAX_ACCOUNTS])
        if len(parts) > MAX_ACCOUNTS:
            label += f" +{len(parts) - MAX_ACCOUNTS} more"
        return _clip(label, MAX_LABEL)
    return remark_label(remark)


def unlabelled_journals(vouchers):
    return [
        v.get("name")
        for v in vouchers
        if v.get("doctype") == "Journal Entry" and not str(v.get("reference_no") or "").strip()
    ]


def label_journal_rows(vouchers, je_lines, bank_account, account_names, remarks):
    """Fill reference_no on Journal Entry rows that have none. Mutates and returns vouchers.

    je_lines: Journal Entry Account rows (parent, account, party), in idx order per parent.
    account_names: {account name: Account.account_name}. remarks: {journal: user_remark}.
    """
    by_journal = {}
    for line in je_lines:
        by_journal.setdefault(line.get("parent"), []).append(line)
    wanted = set(unlabelled_journals(vouchers))
    for voucher in vouchers:
        name = voucher.get("name")
        if voucher.get("doctype") != "Journal Entry" or name not in wanted:
            continue
        label = journal_label(by_journal.get(name, []), bank_account, account_names, remarks.get(name))
        if label:
            voucher["reference_no"] = label
    return vouchers
