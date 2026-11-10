<div align="center">

# Tally Setu

**Your Tally speed, now on ERPNext.**

The Gateway of Tally screen, the F-keys your fingers already know, and one-screen voucher
entry, for accountants moving from Tally to ERPNext.

![Frappe v16](https://img.shields.io/badge/Frappe-v16-0089FF)
![ERPNext v16](https://img.shields.io/badge/ERPNext-v16-0089FF)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

</div>

![The Tally Setu Gateway of Tally screen: company details on the left, the menu with Create highlighted in the middle, and voucher keys on the right](docs/images/gateway-of-tally.jpg)

<table>
  <tr>
    <td width="50%"><img src="docs/images/quick-voucher.jpg" alt="Quick Receipt voucher dialog with party, mode of payment and amount filled in"><br><b>One-screen vouchers</b></td>
    <td width="50%"><img src="docs/images/day-book.jpg" alt="Day Book report with Date, Particulars, Vch Type, Vch No., Debit and Credit columns"><br><b>Day Book, in Tally's layout</b></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/field-help.jpg" alt="Customer form with help text saying the field was your Sundry Debtor ledger name in Tally"><br><b>Help in Tally's words</b></td>
    <td width="50%"><img src="docs/images/my-shortcuts.jpg" alt="Shortcut settings form listing each voucher, its override key and the key in use"><br><b>Your own keys</b></td>
  </tr>
</table>

## Why Tally Setu

Long-time Tally users are fast because they never leave the keyboard. Moving to ERPNext
usually means giving that up: find the list, click New, fill a long form, and repeat.

*Setu* means bridge. Tally Setu keeps the screen and the keys they already know, and posts
real ERPNext documents underneath. ERPNext's own files are never edited.

## What you get

| | |
|---|---|
| **Gateway of Tally** | A full-window home screen with the menu, colours and bold letters of Tally |
| **Quick vouchers** | Press `F4`–`F9` from anywhere in the Desk and enter a voucher on one screen |
| **Day Book** | Tally's layout, one line per voucher, one key away |
| **Your own keys** | Change any shortcut, for the whole site or just for yourself |

## Keyboard cheat sheet

### Anywhere in the Desk

| Key | Alt + Letter scheme | Opens |
|---|---|---|
| `F4` | `Alt+C` | Contra |
| `F5` | `Alt+O` | Payment |
| `F6` | `Alt+I` | Receipt |
| `F7` | `Alt+J` | Journal |
| `F8` | `Alt+S` | Sales |
| `F9` | `Alt+P` | Purchase |
| `Alt+G` | `Alt+G` | Back to the Gateway of Tally |
| `Ctrl+G` | `Ctrl+G` | Go To: search masters, vouchers and reports |
| `Shift+/` | `Shift+/` | Every keyboard shortcut |

The Alt + Letter scheme is for keyboards where F-keys need `Fn` held down, such as a Mac's.

### On the Gateway of Tally

| Key | Opens |
|---|---|
| `C` | **C**reate a master: Customer, Supplier, Item or Account |
| `A` | **A**lter a master |
| `H` | C**H**art of Accounts |
| `V` | **V**ouchers, starting on Payment |
| `K` | Day Boo**K** |
| `B` | **B**alance Sheet |
| `P` | **P**rofit & Loss A/c |
| `T` | Configure your shortcuts |
| `↑` `↓` `Enter` | Move the highlighted row and open it |
| `Esc` | Leave for the Desk home |

These letters only work on the Gateway, and never while you are typing in a field or a
dialog is open.

## Features in detail

### Gateway of Tally

Open **Tally Setu** from the Desk home, or press `Alt+G`. This one page hides the Desk's
sidebar and header, and every other page keeps them.

- **Top bar:** search, plus links to Company and Data Import.
- **Left:** current period and date, your default company, and the date of its last posted
  entry, all read live from the site.
- **Middle:** the menu, with Masters, Transactions and Reports, then Selling and Buying
  documents that Tally's Gateway has no key for.
- **Right:** a Button Bar of voucher keys, showing your own keys. Each button is clickable.
  Getting Started appears here while there are onboarding steps left to do.

The letters are Tally's own. Tally's Banking, Stock Summary, Ratio Analysis, Display More
Reports, Dashboard and Quit are not built, and their letters stay unused, so a letter never
means one thing here and another in Tally.

### Quick vouchers

After you save, the dialog clears and stays open for the next voucher. Press another voucher
key to switch type in place, as you would in Tally.

| Voucher | You enter | ERPNext creates and submits |
|---|---|---|
| Payment, Receipt | Party, Mode of Payment, Amount | Payment Entry |
| Contra | From and To Mode of Payment, Amount | Payment Entry (Internal Transfer) |
| Journal | Debit Account, Credit Account, Amount | Journal Entry |
| Sales | Customer, Item, Qty, Rate | Sales Invoice |
| Purchase | Supplier, Item, Qty, Rate | Purchase Invoice |

Reference No, Posting Date and Remarks sit under **More options**.


### Day Book

One line per voucher, with **Date, Particulars, Vch Type, Vch No., Debit and Credit**.
Particulars is the party or, with no party, the account debited. It opens on today, and you
can filter by date, company and voucher type. Only submitted, uncancelled vouchers appear.

### Your own keys

There are two levels of settings, and the second sits on top of the first:

- **Tally Setu Settings** is the site's keys, set by an admin.
- **My Shortcuts** is each person's own. Press `T` on the Gateway to open it.

Both offer a scheme, a per-voucher key that you set by pressing it, and an on/off switch. The
form warns you about clashes as you edit, and a save applies in your open tab straight away.

A person's key is chosen in this order: their override, their scheme, the site's override,
then the site's scheme.

Three rules protect the site:

- A voucher an admin switches off stays off for everyone.
- An admin can untick **Let Users Set Their Own Shortcuts** to give everyone the site's keys.
- If a later site change would put two vouchers on one key for someone, that person's choices
  are ignored until they fix them.

A key must be `F1`–`F12` or `Alt` plus a letter or digit. `F1`, `F3`, `F11`, `F12`, `Alt+F4`
and `Ctrl+F4` are refused, as the browser or Tally already uses them.

> Shortcuts need permission to create the voucher. A user without Accounts roles gets no
> voucher keys, so `F5` simply reloads the browser for them.

## Installation

You need Frappe v16 and ERPNext v16, which run on Python 3.14.

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/girish3/tally_setu --branch version-16
bench --site your-site install-app tally_setu
```

Then open **Tally Setu** from the Desk home, or press `Alt+G`.


## Contributing

This app uses `pre-commit` to run ruff, eslint, prettier and pyupgrade:

```bash
cd apps/tally_setu
pre-commit install
```

Pull requests target the `version-16` branch.

## License

MIT. See [license.txt](license.txt).

---

Tally and TallyPrime are trademarks of their respective owner. Tally Setu is an independent
project, and is not affiliated with or endorsed by Tally Solutions.
