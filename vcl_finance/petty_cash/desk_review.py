"""Desk-specific presentation and guarded QBO actions; existing posting engines remain authoritative."""
import json

import frappe
from frappe import _
from frappe.utils import cint

from vcl_finance.petty_cash import review, weekpost as W, qbo as Q
from vcl_finance.petty_cash import post as P

PAGE = "petty-cash-accounting-review"
LABEL = "Petty Cash Accounting Review"


def qbo_readiness(wk):
    """One QBO expense per week/float: do not authorize a partial or draft-only week."""
    eligible = [x for x in wk["lines"] if x["in_qbo"] and not x["cash_in"]
                and not x["never_posts"] and x.get("state") != P.EXCLUDED]
    reasons = []
    if wk["status"] != "Approved":
        reasons.append("The weekly cash reconciliation must be approved.")
    if not eligible:
        reasons.append("No expenses for QuickBooks in this week.")
    pending = [x for x in eligible if (x["books"].get("erp") or {}).get("state") != "Submitted"]
    if pending:
        reasons.append(f"{len(pending)} QuickBooks expense(s) have no submitted ERPNext journal.")
    unmapped = [x for x in eligible if not x.get("qbo_account")]
    if unmapped:
        reasons.append(f"{len(unmapped)} expense(s) have no QuickBooks account.")
    return {"reasons": reasons, "eligible": len(eligible),
            "amount": round(sum(x["amount"] for x in eligible), 2)}


@frappe.whitelist()
def status(week_ending, float_name="Cash"):
    wk = review.week(week_ending, float_name)
    q = W._queue_status(week_ending, float_name)
    return {"week": wk, "quickbooks": q, "readiness": qbo_readiness(wk),
            "overlap": Q.overlap_warning(week_ending, float_name)["message"]}


def _checked_week(week_ending, float_name):
    Q._guard()
    sheet = W._sheet(week_ending, float_name)
    W._lock_week(sheet["name"])
    sheet = W._sheet(week_ending, float_name)
    wk = review.week(week_ending, float_name)
    reasons = qbo_readiness(wk)["reasons"]
    if reasons:
        frappe.throw(_("QuickBooks is not ready: {0}").format(" ".join(reasons)))
    return sheet


@frappe.whitelist(methods=["POST"])
@W._retrying
def stage_quickbooks(week_ending, float_name="Cash"):
    sheet = _checked_week(week_ending, float_name)
    queue = W._queue_status(week_ending, float_name)
    if queue and (queue.get("approved") or queue.get("pushed")):
        frappe.throw(_("QuickBooks is already authorized or posted. Do not regenerate this week."))
    result = W._stage(sheet, week_ending, float_name)
    frappe.db.commit()
    return result


@frappe.whitelist(methods=["POST"])
@W._retrying
def approve_quickbooks(week_ending, float_name="Cash", expected_hash=None, overlap_checked=0):
    # No external call from Desk. Existing runner owns QBO credentials, retries and idempotency.
    sheet = _checked_week(week_ending, float_name)
    if not cint(overlap_checked):
        frappe.throw(_("Check the VAT-workbook/QuickBooks overlap before authorizing the push."))
    queue = W._queue_status(week_ending, float_name)
    if not queue or queue.get("pushed") or queue.get("approved"):
        frappe.throw(_("Reload: this week is not waiting for QuickBooks approval."))
    if not expected_hash or queue.get("payload_hash") != expected_hash or queue.get("block_reason"):
        frappe.throw(_("The staged expense changed or contains held lines. Refresh and stage again."))
    # Rebuild with the canonical engine under the week lock. If anything changed since
    # staging, the failed POST rolls back the rebuild; a new stage must be reviewed.
    result = W._stage(sheet, week_ending, float_name)
    current = W._queue_status(week_ending, float_name)
    if result.get("blocked") or current.get("payload_hash") != expected_hash:
        frappe.throw(_("The expense has changed since staging. Stage again and review the new total."))
    return Q.approve_push(current["name"])


def add_accounting_shortcut():
    """Append only this shortcut to the existing Accounting workspace; preserve its layout."""
    if not frappe.db.exists("Workspace", "Accounting") or not frappe.db.exists("Page", PAGE):
        return
    workspace = frappe.get_doc("Workspace", "Accounting")
    content = json.loads(workspace.content or "[]")
    if not isinstance(content, list):
        raise ValueError("Accounting Workspace content is not a list")
    row = next((r for r in workspace.shortcuts if r.type == "Page" and r.link_to == PAGE), None)
    if not row:
        # Do not replace somebody else's identically named shortcut.
        if any(r.label == LABEL for r in workspace.shortcuts):
            frappe.log_error(title="Petty cash Desk shortcut", message="Accounting has a conflicting shortcut label.")
            return
        row = workspace.append("shortcuts", {"label": LABEL, "type": "Page", "link_to": PAGE})
        changed = True
    else:
        changed = False
    if not any(b.get("type") == "shortcut" and b.get("data", {}).get("shortcut_name") == row.label
               for b in content):
        content.append({"id": "pc-review-accounting", "type": "shortcut",
                        "data": {"shortcut_name": row.label, "col": 4}})
        workspace.content = json.dumps(content)
        changed = True
    if changed:
        workspace.save(ignore_permissions=True)
        frappe.clear_cache()
