# UPI Wrapped

A Claude skill that turns your UPI statement into a Spotify-Wrapped-style story of your spending: your Google Pay, PhonePe or Paytm year in review, with a Nice mode and a Savage mode where Claude roasts your spending.

You give Claude the statement PDF from your payment app. You get back one HTML page with about fifteen tap-through story cards, and every card saves as a 1080 × 1920 image for Instagram or WhatsApp.

![Story cards built from the bundled made-up statement](docs/overview.png)

## What you get

- **Story cards:** how many times you paid, money out, your top apps with logos, food delivery, where it went, late-night payments, your week, your biggest buy, your people, your months as phases, your longest streak, your UPI type, and the bill.
- **Nice or Savage:** the same numbers, in kind words or as a roast. Claude writes the lines from your own statement, so they are about you.
- **A quiz:** guess which app got the most of your money before it is revealed.
- **Save and share:** save any card as an image, save them all at once, or use the phone's share sheet. "Hide names" masks every person's name first.
- **A summary page:** totals, every card, a category table, where you paid most often, and a searchable list of every transaction.
- **Honest numbers:** the script checks its totals against the totals printed on your statement before it builds anything. Payees it had to guess are marked "guess".
- **Corrections in plain words:** tell Claude "Mohan Lal is my office canteen" or "that 20,000 was rent" and it rebuilds the page.

Everything is in one HTML file that works offline, on a phone or a laptop, upright or sideways.

## How it differs from a website

A website can read a statement in your browser too. What a skill adds is judgement:

- "Bundl Technologies" is Swiggy, and three spellings of Zepto are one shop.
- 25 small payments to one person's name at 11 am is a tea stall, not a friend.
- A transfer to your own account is not spending.
- The lines are written for your statement, not picked from a list.

## Install

You need [Claude Code](https://claude.com/claude-code) and Python 3.9 or newer.

```bash
git clone https://github.com/ashmitmittal/upi-wrapped-skill.git
mkdir -p ~/.claude/skills
cp -r upi-wrapped-skill/upi-wrapped ~/.claude/skills/
python3 -m pip install pdfplumber
```

`pdfplumber` is the one extra package, used to read the PDF. If pip refuses with an "externally managed" message (common with Homebrew Python on a Mac), either install [uv](https://docs.astral.sh/uv/), which the script then uses by itself, or run `/usr/bin/python3 -m pip install --user pdfplumber`.

## Use

1. Download your statement from your payment app.
   - **Google Pay:** profile picture → See transaction history → download statement (last six months at most).
   - **PhonePe:** History → Download statement. The PDF is usually locked with your registered mobile number.
   - **Paytm:** Balance & History → Download UPI statement.
2. In Claude Code, in the folder with the PDF, say: **"Make my UPI Wrapped from statement.pdf"**.
3. Claude may ask one short question about a few payees it is unsure of, then opens the page.

To try it without a statement:

```bash
python3 ~/.claude/skills/upi-wrapped/scripts/upiwrapped.py demo --dir demo-run
```

## Privacy

- The statement is read by a script on your own computer. Nothing is uploaded by the skill.
- Claude sees the payee names and amounts so it can sort them and write the lines. That is the same as sharing any file with Claude.
- The only network call the script makes is fetching logo icons from Google's public favicon service, asking by brand site name such as `zomato.com`. No statement data is sent. Build with `--offline` to skip it.
- The HTML page contains your transactions. Share the saved card images, not the file.
- The skill never jokes about health, loans, gambling, donations or money sent to people.

## What is tested and what is not

| | Status |
|---|---|
| Google Pay statement | Tested on a real six-month statement: every row read, totals matched the statement to the paisa |
| PhonePe and Paytm statements | Not read natively yet. Claude reads the statement text and builds the rows itself, with the same totals check. This path has not been verified on real files |
| Password-locked PDFs | Supported with `--password`; not verified on a real locked statement |
| The page in Chrome on macOS | Tested: every card, saving images, Hide names, the summary page |
| Share button | Not tested (it needs a real share sheet) |
| Phones, Windows, the Claude app | Not tested yet |
| Credit-card and bank statements | Not supported |

If you run it on a PhonePe or Paytm statement, an issue telling how it went is very welcome.

## What is in the repo

```
upi-wrapped/
  SKILL.md                      what Claude follows
  scripts/upiwrapped.py         the engine: parse, label, build, demo
  assets/template.html          the page, with fonts and code inside
  assets/brands.json            about 100 Indian brands with categories and sites
  references/data-format.md     the data files
  references/statement-formats.md
  examples/demo/                a made-up year of payments
```

No real statement and no brand logos are in the repo. Logos are fetched on your machine when you build.

## Keywords

UPI Wrapped, UPI Wrapped 2026, Google Pay Wrapped, GPay Wrapped, PhonePe Wrapped, Paytm Wrapped, UPI year in review, UPI spending analysis, UPI statement analyser, roast my spending, Claude skill, Claude Code skill.

## Licence and credits

MIT. See [LICENSE](LICENSE). The page bundles html-to-image and three open fonts; see [THIRD_PARTY.md](THIRD_PARTY.md).

This project is not affiliated with NPCI, Google Pay, PhonePe, Paytm, Spotify or any brand whose name or logo appears on a page it builds. "Wrapped" is used to describe a year-in-review format.
