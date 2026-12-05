---
name: upi-wrapped
description: Turn a UPI statement PDF (Google Pay, PhonePe, Paytm) into a Spotify-Wrapped-style story of the person's spending, as one self-contained HTML page with tap-through cards, a Nice or Savage (roast) mode, brand logos, a quiz, a streak calendar, a summary page with every transaction, and one-tap saving of each card as a 1080×1920 image for Instagram or WhatsApp. Use this skill whenever someone shares or mentions a UPI, Google Pay, GPay, PhonePe or Paytm statement or transaction history and wants a wrapped, a year in review, a recap, a roast of their spending, a spending summary, or to see where their money went ("make my UPI wrapped", "roast my spending", "where did my money go this year", "analyse my GPay statement"), even when they don't say the word "wrapped".
---

# UPI Wrapped

You turn a UPI statement into one HTML file the person can open, tap through and share: about fifteen story cards (payments, money out, top apps with logos, food delivery, where it went, late nights, the week, biggest buy, people, months, longest streak, their type, the bill), then a summary page with totals, every card ready to save, category tables and a searchable list of every transaction.

The work is split in two, and the split matters:

- **The engine** (`scripts/upiwrapped.py`, `assets/template.html`, `assets/brands.json`) does everything mechanical: reads the PDF, checks its totals against the ones printed on the statement, does all the arithmetic, downloads logos and builds the page. Do not rewrite it, do not hand-edit the page, and never add up money yourself. A Wrapped with a wrong total is worthless.
- **You** supply the judgement in two small files: `labels.json` (what each payee really is) and `story.json` (the words). This is the part a script cannot do, and it is why the result feels personal.

Needs Python 3.9+ and the `pdfplumber` package for reading PDFs. You usually do not need to do anything: when the package is missing, `parse` restarts itself through `uv` if that is installed, or through `/usr/bin/python3` if that has the package. If it still stops with an install message, run `python3 -m pip install pdfplumber`; on a Mac where pip refuses ("externally managed"), run `/usr/bin/python3 -m pip install --user pdfplumber` and use `/usr/bin/python3` for the engine.

Below, `ENGINE` means `python3 <this skill's folder>/scripts/upiwrapped.py`.

## Privacy rules

A statement is someone's whole financial life. Treat it that way.

- Everything stays on the person's machine. Never upload the statement, the data files or the page anywhere, and never paste rows into a web search.
- The only network call the engine makes is fetching logo icons from Google's public favicon service, asking by brand site name (for example `zomato.com`). No statement data is sent. Use `--offline` on `build` if the person wants no network call at all.
- Do not quote the phone number, email or bank account numbers from the statement in your messages.
- Never joke about health or pharmacy spending, loans, gambling, donations, or money sent to people. The engine rejects Savage lines that name a person or a sensitive category, but the rule is yours to keep even where it cannot check.
- Tell the person once, in the final message: the HTML file contains their transactions, so share the saved card images, not the file.

## How to talk to the person

They may not be technical. Keep every message short, in plain words, with the result first. Do not narrate the steps. Ask at most one question during the whole run (step 3), and only if the answer changes the numbers.

## Workflow

Work in a new folder for this run, for example `./upi-wrapped-run/`. Every command takes `--dir` pointing at it.

### 1. Get the statement

If no PDF was given, tell the person how to get one and wait:

- **Google Pay:** profile picture → "See transaction history" → download statement. It covers at most the last six months.
- **PhonePe:** History → Download statement → pick the period. The PDF is usually locked; the password is normally the registered mobile number.
- **Paytm:** Balance & History → Download UPI statement → PDF.

Several statements can be given at once (two half-years, or two apps). The engine merges them and removes duplicates.

### 2. Read it

```
ENGINE parse statement.pdf [more.pdf ...] --dir RUN [--password XXXX]
```

Three outcomes:

- **MATCH**: every row was read and the sums equal the totals printed on the statement. Continue.
- **MISMATCH**: stop. Read the "unread" lines it prints and `references/statement-formats.md`, fix the cause, and do not build until it matches. Never continue on a mismatch and hope.
- **NOT RECOGNISED**: the layout is not one the engine reads natively. Its text is saved to `RUN/statement.txt`. Follow `references/statement-formats.md` to produce `rows.json` yourself, including the check against the printed totals.

### 3. Say what each payee is

```
ENGINE label --dir RUN
```

This writes `labels.json` with one entry per payee and prints the larger guesses, biggest first (`--min 0` lists every one). Known brands are already right. Your job is the rest; spend your effort on the payees that move the totals, and leave the long tail of tiny one-off payments as guesses. Open `labels.json` and correct entries; `references/data-format.md` has the fields. What to look for:

- **Shops hiding behind company names.** "Bundl Technologies" is Swiggy; "XYZ Hospitality LLP" is a restaurant. Give the everyday name, a category, and a `domain` when it is a brand with a website so its logo can be fetched.
- **The same shop under several spellings.** Give them the same `name` and the engine merges them.
- **People versus local vendors.** Many small or repeated payments to an individual's name at meal or commute times is a chai stall, canteen or auto, not a friend: `vendor`. Large or two-way amounts are a `person`. Money sent to people is not counted as spending. A vendor keeps the category "Local vendors" unless you know what they sell (a vegetable seller can be Groceries).
- **People who only sent money** also have entries, so you can fix or merge their names. Leave their type as `person`.
- **The person's own accounts.** Transfers to themselves are `self` and are left out of both.
- **Do not guess a sensitive meaning.** If a name could be a clinic or a lender, leave it "Unsorted". Salons and home services are "Personal care", which is not sensitive; pharmacies, clinics and hospitals are "Care & health", which is.

Set `guess` to `false` on entries you are sure of. Leave it `true` where you are not; the page marks those rows honestly.

Then ask the person **one** short question covering only the uncertain payees that move the totals most (usually two to four names: a possible self-transfer, a large transfer, a top repeated name). For example: "Three quick checks before I build: is 'Riya HDFC' your own account? Is Karan Mehta a friend or a payment for something? Is Mohan Lal (25 small payments) a shop near you?" Apply the answers. If they do not answer, keep your best guess and say so at the end.

### 4. Build once and read the numbers

```
ENGINE build --dir RUN
```

This writes `RUN/stats.json` and a working page with plain default lines. It also tells you which brands had no usable icon. Read `stats.json` now (fields are explained in `references/data-format.md`). Every number you write in the next step must come from it. Each month in `months` lists its top shops, top categories and biggest payment, which is what you need for naming the months.

### 5. Write the story

Create `RUN/story.json` (format in `references/data-format.md`). This is where the page becomes theirs:

- **`lines`**: for each card, a `nice` and a `savage` line. Nice is warm and factual. Savage is a roast: short, specific, funny, never cruel. Build each one on a real detail from `stats.json` that is particular to this person, not on a generic joke. "28 Country Delight orders. The cow knows your name." beats "You spend a lot on groceries."
- **`months`**: a two-or-three-word name and one fact per month, from what actually stood out that month in `stats.json` ("Milk September", "13 Country Delight orders"). Use `brand` for a logo or `icon` for a picture.
- **`type`**: optionally replace the engine's default type with a sharper title and line for each mode.
- **`notes`**: optional red-pen notes on the bill for Savage mode, keyed by category.

Rules that the engine checks, and that you should get right the first time: any number over 12 must appear in `stats.json` (the fixed values 15, 50 and 100 that the page itself uses are allowed); Savage lines must not name a person or a payee in a sensitive category, or use words such as pharmacy, hospital, loan, EMI or gambling; no notes on sensitive categories. Rules it cannot check: write in simple English, one or two short sentences per line, no emoji, and nothing about caste, religion, gender, health, debt or how much money they have overall.

### 6. Build again

```
ENGINE build --dir RUN
```

If it prints `STORY CHECK` lines, the page was not rebuilt and the old one is still on disk. Fix those lines in `story.json` and build again. Do not use `--force` to get past a real error.

### 7. Hand over

Open `RUN/upi-wrapped.html` for the person (`open` on macOS, `start` on Windows, `xdg-open` on Linux). Then send one short message:

1. The file, as a link on its own line.
2. Two or three headline numbers (period, payments, money out).
3. How to use it: tap the right side to move on, pick Nice or Savage, "Save image" saves the card you are on, "Summary" has every card and every transaction.
4. What you guessed. Name the two or three biggest guesses and say they can correct you in plain words.
5. The privacy line: share the card images, not the HTML file.

### 8. Corrections

When the person says "Mohan Lal is my office canteen" or "that 20,000 was rent", edit `labels.json` (and `story.json` if a line depended on it), run `build` again, and reopen the page. This is the feature a website cannot offer; do it gladly and fast.

## Good to know

- The page is one file with fonts and code inside it. It needs no internet to open or to save images.
- Cards appear only when there is data for them (no food-delivery card for someone who never orders).
- Statements shorter than a year are fine. The page names the period it has and never calls it a year unless it is one. A streak that begins on the first day of the statement is shown as "at least N days".
- `ENGINE demo --dir demo-run` builds the page from made-up data, for trying the skill without a statement.
- Credit-card statements are not supported yet.
