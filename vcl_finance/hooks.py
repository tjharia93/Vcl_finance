app_name = "vcl_finance"
app_title = "VCL Finance"
app_publisher = "Vimit Converters Limited"
app_description = "VCL Finance — petty cash and finance workflows for ERPNext"
app_email = "tanuj.haria@vimit.com"
app_license = "MIT"
app_version = "0.1.0"

# Includes in <head>
# ------------------
app_include_css = "/assets/vcl_finance/css/petty_cash.css"
app_include_js = "/assets/vcl_finance/js/petty_cash.js"

# Website assets — also load on /petty-cash/* portal pages
web_include_css = "/assets/vcl_finance/css/petty_cash.css"
web_include_js = "/assets/vcl_finance/js/petty_cash.js"

# Installation patch list
# -----------------------
# Run after install: seed Petty Cash Category and the 5 vehicle plates, then the
# Book Alignment audited lines and QBO crosswalk.
after_install = "vcl_finance.install.after_install"

# Document events
# ---------------
# The one-way mirror: every Petty Cash Sheet save reconciles its child rows into
# Petty Cash Entry. Wired here rather than in the sheet controller so the shadow
# model stays removable without touching the capture path. Synchronous on purpose —
# no enqueue, no scheduler (Frappe Cloud pauses the scheduler on every deploy) — and
# the mirror swallows its own exceptions so it can never block a custodian's save.
doc_events = {
    "Sales Invoice": {"before_validate": "vcl_finance.workspace.dimensions.apply_new_invoice_dimensions"},
    "Purchase Invoice": {"before_validate": "vcl_finance.workspace.dimensions.apply_new_invoice_dimensions"},
    "Journal Entry": {
        "validate": "vcl_finance.workspace.guards.journal_validate",
        "before_submit": "vcl_finance.workspace.guards.journal_before_submit",
        "on_submit": "vcl_finance.workspace.guards.journal_on_submit",
        "on_cancel": "vcl_finance.workspace.guards.journal_on_cancel",
    },
    "Petty Cash Sheet": {
        "on_update": [
            "vcl_finance.petty_cash.mirror.on_sheet_update",
            # Submitting is the custodian saying the week is finished — the last
            # look before sign-off. It enqueues, so a slow mail server cannot
            # hold up a save, and it fires once per sheet.
            "vcl_finance.petty_cash.review_pack.maybe_send",
        ],
    },
}

# /banking (ERPNext v16 core bank reconciliation): label journal suggestions whose
# Reference No is blank with what the journal is ("Bank Charges - Co-op"). Calls ERPNext's
# method first, so permissions, matching and ranking are unchanged. See banking/overrides.py.
override_whitelisted_methods = {
    "erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool.get_linked_payments": "vcl_finance.banking.overrides.get_linked_payments",
}

permission_query_conditions = {"VCL Finance Record": "vcl_finance.workspace.guards.record_query", "GL Entry": "vcl_finance.workspace.guards.gl_query"}
before_migrate = ["vcl_finance.workspace.install.ensure_roles"]
has_permission = {"VCL Finance Record": "vcl_finance.workspace.guards.record_has_permission", "GL Entry": "vcl_finance.workspace.guards.gl_has_permission"}

# Scheduled jobs
# --------------
# One weekly job: read what Finance actually chose when approving, and propose the
# map changes that follow. It only reads and only proposes — see override_review
# for why an agent that rewrote the map on its own would be the wrong design.
scheduler_events = {
    "weekly": [
        "vcl_finance.petty_cash.override_review.weekly",
    ],
}

# Fixtures
# --------
# Ship the restricted "Petty Cash User" role (Phase 5 login). Filtered so we
# only export this app's own role, not every Role on the site.
fixtures = [
    {"dt": "Role", "filters": [["role_name", "in", ["Petty Cash User"]]]},
]


# Callable from print formats. ``petty_cash_loan_rows`` is every loan across all weeks,
# whether the week keeps its lines as rows on the sheet or as entries.
jinja = {
    "methods": [
        "vcl_finance.petty_cash.api.petty_cash_loan_rows",
    ],
}

# Native Desk accounting review: append its shortcut after Workspace/Page sync.
after_migrate = ["vcl_finance.petty_cash.desk_review.add_accounting_shortcut"]
