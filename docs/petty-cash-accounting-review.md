# Petty Cash Accounting Review — ERPNext Desk

## Scope
The standard Page `/app/petty-cash-accounting-review` is registered by VCL Finance
under the existing Accounting workspace (shortcut added idempotently on migrate/install).
Accounts User can save coding; Accounts Manager/System Manager have the same Finance
tick and posting permissions as the original Compass review. No new ledger DocTypes,
credentials, scheduler, or direct Intuit client. Existing Compass page remains available.

- Read and save through `petty_cash.review`; create/update draft journals through
  `review.post_done`. Current ERPNext journals are linked and their real document states
  are displayed. Weekly cash-count / final approval still uses the original sheet and
  its existing submit controls (which may submit journals on approval).
- Stage a QuickBooks Expense through `weekpost._stage`, under the existing week lock.
  Require approved weekly reconciliation, all in-scope QuickBooks expenses in submitted
  ERPNext journals and mapped accounts; exclude cash-in and companies outside QuickBooks.
- Authorize an unapproved queue row only after checking overlap with the VAT workbook,
  checking the hash shown on the page and re-deriving the payload under the same lock.
  This is not direct posting: the existing CommandCentre runner owns the token and pushes.
  Never auto-enable the existing site-config setting for automatic QuickBooks authorization.
- The shortcut patch appends one block to the existing Workspace rather than replacing it.

## Release acceptance (development copy first)
1. Install/migrate VCL Finance on a test site, clear cache, open Accounting, confirm the
   shortcut is visible to Accounts roles, and verify direct route denies other users.
   Repeat migration; check that Accounting layout and shortcut count are unchanged.
2. Compare one historical week and one open week against Compass: floats, status, amounts,
   receipts, rows, company/group separation, and per-book state. Include a cash top-up,
   Other, non-QBO company, excluded line and already-posted line.
3. Save a receipt/VAT/account choice on a synthetic unposted entry as Accounts User; verify
   that coding saves without a Finance tick. Repeat as Accounts Manager, verify tick,
   override-reason and posted-line restrictions, and test the QBO account search.
4. Add synthetic reviewed transactions to a draft, retry, and verify no duplicate journal;
   verify that the draft does not submit automatically. Check the displayed links and states.
5. Verify QuickBooks stage is disabled for partial, draft-only, unapproved, or unmapped weeks;
   then stage a complete synthetic week in the test environment with the runner disabled.
   Confirm payload, amount, account IDs, transaction references and excluded lines; simulate
   overlap refusal / changed hash / already authorized. Do not authorize production expenses
   solely to check the interface.
6. Run `python -m unittest vcl_finance.petty_cash.tests.test_desk_review -v` and the existing
   petty cash test suite. Check narrow and desktop layouts using the actual installed ERPNext
   version. Frappe Cloud deployment follows normal staging and review procedures.

Rollback: revert this feature branch, migrate and remove only the new Accounting shortcut
and Page metadata if needed. Existing data and Compass services are untouched.
