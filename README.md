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
out like Tally's own Gateway of Tally screen — three columns: company info on the
left (the user's default company, today's date, the financial year it falls in, and
the company's currency, read from the site each time the page opens, not typed into
the page), a menu card in the middle (Masters → Transactions → Reports, then
the ERPNext documents Tally's Gateway has no key for), and a "Button Bar" of every
keyboard shortcut on the right, mirroring Tally's own F-key strip. Like real Tally,
one letter in the menu is bold — press that bare letter (no Alt) while on this page
to jump straight there, same as Tally's own single-key Gateway navigation (e.g.
**H** for Chart of Accounts, **B** for Balance Sheet; the full list is below);
scoped to only this page, so it never interferes with typing anywhere else in the
Desk. The menu also has a highlighted row, as in Tally: **↑ ↓** move it (wrapping at
the ends), **Enter** opens it, and the mouse or Tab moves it too. It starts on
Vouchers, and is back on the row you left when you return to the page. The arrow
keys and Enter do nothing while you are typing in a field or a dialog is open. An onboarding checklist ("Tally Setu Onboarding") sits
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
| `Alt+G` | Go to the Gateway of Tally (this app's workspace) from anywhere in the Desk |
| `Shift+/` (`?`) | Full keyboard shortcut list (built into Frappe) |

The F-keys are the same keys Tally uses on Windows, and `Alt+G` is Tally's own "Go To".
Day Book has no F-key in Tally — there it's reached with `K` from the Gateway screen,
which this app's workspace mirrors. Tally Setu also has its own icon on the Desk home
screen, opening the workspace with a sidebar of vouchers, reports and shortcut settings.

**Remapping.** Keys are set in two places, and the second sits on top of the first:

- **Tally Setu Settings** (an admin; search for it in the Desk) sets the site's keys.
- **Configure Shortcuts** (everyone; press `T` on the Tally Setu workspace, or use the link
  in its Button Bar) is a person's own choices. It opens *My Shortcuts*, made the first
  time, with a **Site Defaults** button back to the first for anyone who may open it.

Both forms have the same fields:

- **Shortcut Scheme** — `Tally (F-keys)` (the table above) or `Alt + Letter`
  (`Alt+C/O/I/J/S/P`), for keyboards where F-keys need Fn held down, such as a Mac's. A
  person can leave theirs blank to use the site's.
- **Override Key** — replace the key of a single voucher, e.g. `F10` or `Alt+R`. Click
  the box and press the key you want rather than typing its name (`Backspace` clears
  it); what gets saved is exactly what the browser will match.
- **Enabled** — untick to turn a voucher's shortcut off.
- **Reset to Defaults** (button, top of the form) — back to Tally's own keys; on a
  person's form, **Use Site Defaults** drops their choices.

A person's key for a voucher is, in order: their own override, else their own scheme's
key (which replaces the site's overrides too, as their whole base set), else the site's
override, else the site's scheme. Two rules protect the site: **a voucher an admin
switches off stays off for everyone**, and the admin can untick **Let Users Set Their
Own Shortcuts** on the site settings to give everyone the site's keys. If the site's
keys later change so that someone's choices would put two vouchers on one key, that
person's choices are ignored until they fix them, instead of both vouchers binding
to the key.

The keys shown on the Tally Setu workspace — its Button Bar, and the key beside each
voucher in the menu — and in the quick-entry dialogs' titles are the current user's own.
A voucher whose shortcut is turned off shows a dash.

Under the table the form says, as you edit and before you save, what a save would
refuse and which of your keys the Desk already uses for something else (e.g. `Ctrl+S`).

A key must be `F1`–`F12` (any modifiers) or `Alt` plus a letter or digit; a bare letter
or `Ctrl+letter` would clash with typing and with the browser. `F1`, `F3`, `F11`, `F12`,
`Alt+F4` and `Ctrl+F4` are refused as the browser's (or Tally's) own, and two vouchers
can't share a key. Saving applies the change in your open tab immediately. A change to
the site's keys reaches everyone at their next page load, and a person's own change
affects only them.

Which key opens which voucher is decided on the server (`tally_setu/shortcuts.py`),
sent to the browser as `frappe.boot.tally_setu`, and bound by
`tally_setu/public/js/shortcut_registry.js` — so no key is hardcoded in the JS.

Separately, real Tally also lets you press a bare letter (no modifier) to jump
straight to a menu item while looking at the Gateway of Tally screen. The
workspace's center menu carries the same convention, with Tally's own letters,
shown in bold:

| Key | Opens | In Tally |
|---|---|---|
| `C` | Create — asks which master (Customer, Supplier, Item, Account), then opens a new one | Create |
| `A` | Alter — asks which master, then opens its list (Account opens the chart of accounts) | Alter |
| `H` | Chart of Accounts | Chart of Accounts |
| `V` | Vouchers — the quick-entry dialog on Payment; `F4`–`F9` switch the type | Vouchers |
| `K` | Day Book — one line per voucher, laid out like Tally's (see below) | Day Book |
| `B` | Balance Sheet | Balance Sheet |
| `P` | Profit and Loss Statement | Profit & Loss A/c |
| `T` | Configure Shortcuts (your own shortcut settings), in the Button Bar | — (Tally's `F12` is the browser's developer tools) |

**Day Book** is a report of its own (`tally_setu/tally_setu/report/day_book`), built from
the ledger the way Tally lays it out: *Date, Particulars, Vch Type, Vch No., Debit,
Credit*, one line per voucher. Particulars is the party (or, with no party, the account
debited, with "(as per details)" when there are several), and the amount sits on that
side. It opens on today; set the dates, company or a voucher type in the filters. Only
submitted, uncancelled vouchers appear, since that is what reaches the ledger.

Tally's Gateway has more entries than this app covers — Banking `N`, Stock Summary
`S`, Ratio Analysis `R`, Display More Reports `D`, Dashboard `O`, Quit `Q`. Those
letters are left unused rather than given another meaning, so a letter never
means one thing here and another in Tally. ERPNext documents Tally's Gateway has
no key for (Quotation, Sales Order, Sales/Purchase Invoice, Purchase Order) are
listed in the menu as plain links.

Only active on the Tally Setu workspace itself (checked via `frappe.get_route()`),
never while typing in a field (Frappe's own shortcut dispatcher already skips the
handler whenever an input/textarea is focused), and not while a dialog is open — so
it can't misfire elsewhere in the Desk or hijack normal typing. Frappe's own
Workspace view separately binds every letter a-z to "open the navbar search" on the
same page; without extra handling both would fire on the same keypress, so
`gateway.js` strips just these reserved letters from that built-in binding on this
page, leaving it untouched for every other letter and every other workspace.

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
