### Tally Setu

Tally-style keyboard voucher entry for ERPNext — for accountants who learned their
speed on Tally's F-key shortcuts and don't want to lose it after migrating.

### What it does

Three pieces working together to make ERPNext feel familiar to accountants coming
from Tally, scoped to Accounting + Selling + Item (no Inventory/Manufacturing):

**1. Quick voucher entry.** Global keyboard shortcuts open a minimal, single-screen
voucher dialog — no navigating to a list, clicking New, or leaving the keyboard.
After each entry, the dialog clears itself and stays open, ready for the next
voucher, instead of dropping you back at a list view. While the dialog is open,
pressing a different voucher-type shortcut switches it in place — same idea as
changing voucher type mid-entry in Tally, instead of closing and reopening.

**2. The "Tally Setu" Workspace.** A home screen (Desk sidebar → Tally Setu) laid
out like Tally's own Gateway of Tally screen — three columns: company info (name,
current fiscal period, base currency) on the left, a single sequential numbered
menu of every master/voucher/report in the middle (Customer → Chart of Accounts →
Selling → Buying → Accounting Vouchers → Day Book → Reports), and a "Button Bar"
of every keyboard shortcut on the right, mirroring Tally's own F-key strip. Like
real Tally, one letter in each of the 12 linked menu rows is bold — press that
bare letter (no Alt) while on this page to jump straight there, same as Tally's
own single-key Gateway navigation (e.g. **H** for Chart of Accounts, **B** for
Balance Sheet); scoped to only this page, so it never interferes with typing
anywhere else in the Desk. An onboarding checklist ("Tally Setu Onboarding") sits
below, walking through Create a Ledger → Create a Stock Item →
Sales/Purchase/Payment/Journal Voucher → Day Book, each step explaining the
ERPNext equivalent.

**3. Inline field help text.** ~18 curated fields on Customer, Supplier, Item,
Quotation, Sales Order, Sales Invoice, Purchase Order, Purchase Invoice, Payment
Entry, and Journal Entry carry a short "In Tally, this was called X" description,
via Property Setters — ERPNext's own doctype files are never touched.

Currently supported shortcuts:

| Shortcut | Opens |
|---|---|
| `F4` | Quick Contra (cash/bank transfer) |
| `F5` | Quick Payment |
| `F6` | Quick Receipt |
| `F7` | Quick Journal |
| `F8` | Quick Sales voucher (single item line) |
| `F9` | Quick Purchase voucher (single item line) |
| `Shift+/` (`?`) | Full keyboard shortcut list (built into Frappe) |

These are the same keys Tally uses on Windows. Day Book has no F-key in Tally —
there it's reached with `K` from the Gateway screen, which this app's workspace
mirrors.

Which key opens which voucher is decided on the server (`tally_setu/shortcuts.py`),
sent to the browser as `frappe.boot.tally_setu`, and bound by
`tally_setu/public/js/shortcut_registry.js` — so no key is hardcoded in the JS.
Each action also has a Mac-friendly `Alt+letter` alternative (Mac F-keys need Fn
held down) defined next to its F-key, ready to be selected from the upcoming
settings page.

Separately, real Tally also lets you press a bare letter (no modifier) to jump
straight to a menu item while looking at the Gateway of Tally screen — the
workspace's center menu carries the same convention, with the shortcut letter
bold in each of its 12 linked rows:

| Key | Opens | Key | Opens |
|---|---|---|---|
| `C` | Customer | `R` | Purchase Order |
| `U` | Supplier | `P` | Purchase Invoice |
| `I` | Item | `D` | Day Book |
| `H` | Chart of Accounts | `B` | Balance Sheet |
| `Q` | Quotation | `L` | Profit and Loss Statement |
| `O` | Sales Order | | |
| `S` | Sales Invoice | | |

Only active on the Tally Setu workspace itself (checked via `frappe.get_route()`)
and never while typing in any field (Frappe's own shortcut dispatcher already
skips the handler whenever an input/textarea is focused) — so it can't misfire
elsewhere in the Desk or hijack normal typing. Frappe's own Workspace view
separately binds every letter a-z to "open the navbar search" on the same page;
without extra handling both would fire on the same keypress, so
`tally_setu.bundle.js` strips just these 12 reserved letters from that built-in
binding on this page, leaving it untouched for every other letter and every
other workspace.

Payment/Receipt/Contra create and submit a real ERPNext Payment Entry via a
whitelisted `create_voucher` API, reusing ERPNext's own account-resolution helpers
(`get_party_account`, `get_bank_cash_account`) so behavior stays in sync with core
ERPNext instead of being re-derived — Contra is simply `payment_type = "Internal
Transfer"` with both sides resolved from Mode of Payment, no party. Journal creates
a minimal two-line Journal Entry (`create_journal_voucher`) — one debit account,
one credit account, one amount — with the Account fields filtered to exclude
Receivable/Payable accounts, since a party-specific adjustment belongs on a
Payment Entry instead. Sales/Purchase create a single-line Sales/Purchase Invoice
(`create_sales_voucher`/`create_purchase_voucher`) — just Item, Qty, and Rate.
`update_stock` is deliberately left at its default (off): this app is scoped to
Accounting/Selling/Item, not Inventory, so a quick voucher posts purely as an
accounting document, no warehouse field needed and no stock movement triggered.

### Roadmap

- A quick party ledger/statement lookup shortcut (running balance + recent
  transactions, without navigating the full Accounts Receivable report)
- A Company switcher shortcut (Tally's `F3`) — ERPNext has no equivalent
  mechanism today, so this means new functionality, not just a new shortcut
- PageUp/PageDown to step through recent vouchers of the same type inside the
  dialog (stretch goal)

### Requirements

Frappe v16 + ERPNext v16.

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch version-16
bench install-app tally_setu
```

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/tally_setu
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

mit
