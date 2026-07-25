### Tally Setu

Tally-style keyboard voucher entry for ERPNext — for accountants who learned their
speed on Tally's F-key shortcuts and don't want to lose it after migrating.

### What it does

Adds global keyboard shortcuts to the ERPNext Desk that open a minimal,
single-screen voucher entry dialog — no navigating to a list, clicking New, or
leaving the keyboard. After each entry, the dialog clears itself and stays open,
ready for the next voucher, instead of dropping you back at a list view.

Currently supported vouchers:

| Shortcut | Voucher | Party Type defaults to |
|---|---|---|
| `Alt+O` | Payment | Supplier |
| `Alt+I` | Receipt | Customer |

These are temporary bindings, chosen for reliable cross-platform testing (no Fn-key
fuss on Mac); the intent is to move to Tally-authentic `F5`/`F6` once F-key handling
is confirmed across browsers — see the comments in
`tally_setu/public/js/tally_setu.bundle.js`.

Each voucher creates and submits a real ERPNext Payment Entry via a whitelisted
`create_voucher` API, reusing ERPNext's own account-resolution helpers
(`get_party_account`, `get_bank_cash_account`) so behavior stays in sync with core
ERPNext instead of being re-derived.

### Roadmap

- Remaining Tally voucher types in their original F-key order: Journal (F7),
  Contra (F4), Sales (F8), Purchase (F9)
- A Tally-style "Gateway" home Workspace
- In-place voucher-type switching without closing the dialog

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
