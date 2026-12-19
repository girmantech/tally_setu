<div align="center">

# Tally Setu: Gateway of Tally and TallyPrime keys inside ERPNext

### Your Tally speed, now on ERPNext.

Same Gateway. Same F-keys. Real ERPNext underneath.

![Frappe v16](https://img.shields.io/badge/Frappe-v16-0089FF)
![ERPNext v16](https://img.shields.io/badge/ERPNext-v16-0089FF)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

</div>

![The Tally Setu Gateway of Tally screen: company details on the left, the menu with Create highlighted in the middle, and voucher keys on the right](docs/images/gateway-of-tally.jpg)

## Why Tally Setu

Accountants are fast in Tally because they never leave the keyboard. *Setu* means bridge:
it brings that speed to ERPNext, so your team moves over without starting from zero.

- **Feels like home:** the Gateway of Tally screen, with its menu and bold letters
- **Keyboard first:** press `F5`, enter the voucher, press `Enter`, and go again
- **Real ERPNext:** every entry is a genuine ERPNext document
- **Your keys:** change any shortcut, for the whole site or just for yourself

## See it in action

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/gateway-of-tally.jpg" alt="The Tally Setu Gateway of Tally screen: company details on the left, the menu with Create highlighted in the middle, and voucher keys on the right"><br><b>Tally UI in ERPNext</b></td>
    <td width="50%" valign="top"><img src="docs/images/quick-voucher.jpg" alt="Quick Receipt voucher dialog with the Cash ledger, customer, current balances, amount, the customer's pending bills settled oldest first with the rest kept as an advance, and narration"><br><b>One-screen vouchers</b></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/day-book.jpg" alt="Day Book report with Date, Particulars, Vch Type, Vch No., Debit and Credit columns"><br><b>Day Book, in Tally's layout</b></td>
    <td width="50%" valign="top"><img src="docs/images/field-help.jpg" alt="Customer form with help text saying the field was your Sundry Debtor ledger name in Tally"><br><b>Help in Tally's words</b></td>
  </tr>
</table>

## Keys you already know

**Anywhere in the Desk**

| `F4` | `F5` | `F6` | `F7` | `F8` | `F9` | `Alt+G` | `Ctrl+G` |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Contra | Payment | Receipt | Journal | Sales | Purchase | Gateway | Go To |

**On the Gateway**

| `C` | `A` | `H` | `V` | `K` | `B` | `P` | `T` |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Create | Alter | Chart of Accounts | Vouchers | Day Book | Balance Sheet | Profit & Loss | Your shortcuts |

**Inside a voucher**

| `Enter` | `Ctrl+A` | `F2` | `PageUp` / `PageDown` | `Esc` |
|:---:|:---:|:---:|:---:|:---:|
| Next field; on an empty line, end the list | Save | Date | Earlier vouchers | Quit |

Sales and Purchase take many items and preview the taxes before you save. Purchase starts, as
in Tally, with the supplier's invoice number and date. Journal takes many Dr and Cr lines and
shows the difference. Receipt and Payment settle the party's pending bills, oldest first, and
keep the rest as an advance.

`K` opens ERPNext's own Day Book on ERPNext 16.60 and later, and Tally Setu's, in Tally's
layout, on earlier versions.

## Install

Needs Frappe v16 and ERPNext v16.

**On Frappe Cloud:** install Tally Setu from the [Frappe Cloud Marketplace](https://cloud.frappe.io/marketplace/apps/tally_setu).

**On your own bench:**

```bash
bench get-app https://github.com/girmantech/tally_setu --branch version-16
bench --site your-site install-app tally_setu
```

Then press `Alt+G` to open the Gateway.

## Questions

**Does Tally Setu move my data from Tally?**
No. It changes how your team enters and reads vouchers in ERPNext, not what is in ERPNext. Bring your Tally masters, opening balances and vouchers across first, with a migration app or service.

**Which versions does it work with?**
Frappe v16 and ERPNext v16. There is no version for v15 or earlier.

**Is it free?**
Yes. Tally Setu is open source under the MIT licence, on Frappe Cloud and on your own bench.

**Does it change how ERPNext stores my entries?**
No. Each voucher is saved as a normal ERPNext Sales Invoice, Purchase Invoice, Payment Entry or Journal Entry, with ERPNext's own validations, permissions and reports.

**Does the rest of ERPNext still work as before?**
Yes. The Gateway opens on `Alt+G` and the voucher keys work anywhere in the Desk. Admins can change any key for the whole site, and each user can set their own.

---

<sub>MIT licensed. Tally and TallyPrime are trademarks of their respective owner. Tally Setu is an independent project, not affiliated with or endorsed by Tally Solutions.</sub>
