# Statement formats

## Google Pay (read natively, tested)

A "Transaction statement" PDF. The first page prints the period and two totals, Sent and Received. Each transaction is three lines:

```
01 Jun, 2026  Paid to Zepto Marketplace Pr           ₹245
06:20 PM      UPI Transaction ID: 100000000001
              Paid by Example Bank 0000
```

Received money reads "Received from NAME" with "Paid to BANK" on the third line. The engine reads this layout, including when the PDF text has lost its spaces. Google Pay only offers the last six months, so a full year needs two statements downloaded half a year apart.

If `parse` reports a MISMATCH on a Google Pay file, the usual causes are a new line shape (look at the "unread" lines it prints) or a page that failed to extract. Do not build. Work out which rows are missing, and if the layout has changed, follow the section below for that file.

## PhonePe and Paytm (not read natively yet)

The engine has no native reader for these, because it has not been developed against real files. `parse` will say NOT RECOGNISED and save the text to `statement.txt`. You then build `rows.json` yourself. This is slower but works for any layout, and the same check protects the result.

1. **Read `statement.txt`.** Find the repeating shape of one transaction: where the date, time, name, direction (paid, received, debit, credit), amount and transaction id sit. Find the totals the statement prints, if any.
2. **Write a small throwaway script** in the run folder that turns `statement.txt` into `rows.json` in the format in `data-format.md`. Do not type rows out by hand; a script can be re-run and checked. Keep the direction exact: money out is `paid`, money in is `received`.
3. **Check it.** Sum the `paid` and `received` amounts and compare them with the printed totals, and compare the row count with any count the statement prints. Set `"checked": true` only when they agree. If the statement prints no totals, count the transactions on two or three pages by eye against your rows, set `"checked": false`, and tell the person the totals could not be confirmed against the statement.
4. **Keep private header details out.** Do not copy the phone number, email or full account numbers into `rows.json`. Put only the name words in `you`.
5. Continue with `label` as usual.

Notes that may help, from the apps' help pages and not verified on real files:

- PhonePe statements are usually password-locked; the password is normally the registered mobile number. Pass it with `--password`. If a PDF will not open, ask the person for the password; never guess it repeatedly.
- PhonePe lists a transaction as "Paid to NAME" or "Received from NAME" with DEBIT or CREDIT, an amount, a transaction id and a UTR number. Use the transaction id as `id`.
- Paytm's UPI statement can also be downloaded as Excel. If the person has the Excel file, reading that is more reliable than the PDF.

## Any other layout

Bank statements and credit-card statements are out of scope for now. If the person gives one, say so plainly and ask for a UPI app statement.
