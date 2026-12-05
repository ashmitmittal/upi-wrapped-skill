# Data files

All files live in the run folder. The engine writes `rows.json`, `labels.json` (first draft), `stats.json` and `upi-wrapped.html`. You edit `labels.json` and write `story.json`.

## rows.json

Written by `parse`. Write it by hand only for a statement layout the engine does not read (see `statement-formats.md`).

```json
{
  "app": "Google Pay",
  "files": ["statement.pdf"],
  "checked": true,
  "checks": [{"file": "statement.pdf", "rows": 2, "sent": 245.0, "received": 120.0, "printed": {"sent": 245.0, "received": 120.0}, "match": true, "unread_lines": 0}],
  "you": ["firstname", "surname"],
  "rows": [
    {"t": "2026-06-01T18:20", "kind": "paid", "party": "Zepto Marketplace Pr", "amount": 245.0, "id": "100000000001", "account": "Example Bank 0000"},
    {"t": "2026-06-02T11:45", "kind": "received", "party": "A Friend", "amount": 120.0, "id": "100000000002"}
  ]
}
```

- `t`: local date and time, `YYYY-MM-DDTHH:MM`, 24-hour.
- `kind`: `paid` or `received`.
- `party`: the name exactly as the statement prints it.
- `id`: the UPI transaction id. It is how duplicates across files are removed, so it must be the real one.
- `checked`: `true` only when the sums of `paid` and `received` equal the totals printed on the statement.
- `you`: lower-case words from the account holder's name, used to spot transfers to themselves. May be empty.
- Rows must be in time order.

## labels.json

One entry per payee, keyed by the payee name in lower case with everything except letters and digits removed.

```json
{
  "bundltechnologiespvtltd": {
    "raw": ["Bundl Technologies pvt Ltd"],
    "count": 4,
    "total": 761,
    "name": "Swiggy",
    "category": "Food delivery",
    "type": "shop",
    "domain": "swiggy.com",
    "guess": false,
    "why": "known brand"
  }
}
```

Fields you may change:

| Field | Meaning |
|---|---|
| `name` | The everyday name to show. Entries with the same `name` are merged into one shop. |
| `category` | One of: Groceries, Food delivery, Eating out, Fuel & vehicle, Travel, Shopping, Bills & subscriptions, Personal care, Care & health, Entertainment, Local vendors, Unsorted. Use `People` with type `person` and `Self transfer` with type `self`. A `vendor` may take any of the spending categories. |
| `type` | `shop` (a business), `vendor` (a small local seller paid under a person's name), `person` (a friend, relative, landlord; not counted as spending), `self` (their own account; left out). |
| `domain` | The brand's website, such as `zomato.com`. The engine fetches its icon for the logo. Leave it out for local shops. |
| `tile` | Optional fallback when there is no usable icon: `{"bg": "#1d3f8f", "fg": "#ffffff", "txt": "IR"}`. |
| `guess` | `true` while unsure. Guessed rows are marked on the page. |

Do not change `raw`, `count` or `total`. Running `label` again keeps your edits and adds any new payees.

People who only sent money (and were never paid) also get an entry, with `count` 0 and `received` and `received_total` filled in. Change their `name` to fix or merge spellings.

A logo is fetched only for brands that actually appear with a logo on the page (top apps, food delivery, most-often list, month tiles). `build` names any brand whose icon was missing or too small; give those a `tile` if you want them styled.

Sensitive categories are Care & health (pharmacies, clinics, hospitals), Loans & EMI, Gambling and Donations. The last three are not in the default list; use them when they clearly apply. Nothing in a sensitive category is ever joked about or shown as the biggest buy. Personal care (salons, home services, gyms) is not sensitive.

## stats.json

Written by `build`. Read-only. It is the only source of numbers for `story.json`. Useful parts:

- `period`, `totals` (payments, spend, people, received, perDay, median; `people` here is rupees sent to people)
- `categories`, `shops`, `apps` (top brand apps by money), `visited` (by count), `foods`, `delivery`
- `months` (per month: spend, money sent to people, the engine's default title and fact, `topShops` by number of payments, `topCategories`, and `biggest`, the largest non-sensitive payment)
- `weekdays`, `topDay`, `early` (Monday to Wednesday total), `hours`, `peakHour`, `late` (payments between 11 PM and 5 AM, with the latest one's time and payee)
- `streak`, `activeDays`, `quietDays`, `bigDay`, `bigBuy`
- `people` (top six by money), `peopleTotal` (how many different people were paid), `often` (the person paid most often), `back` (what that person sent back), `receivedFrom`, `vendors`, `vendorCount`, `oftenPaid`
- `small` (`u50` and `u100`: payments of ₹50 or less and ₹100 or less; `share100` is the percentage), `chai` (money out divided by ₹15, a cutting chai), `constants` (the fixed 15, 50 and 100 used on the page)
- `type` (the engine's default type), `cards` (the cards this person gets, in order; it always includes `start` and `all-cards`, which are the start screen and the summary page, so `storyCards` is two fewer)
- `merged` (shops that appeared under several spellings), `guesses` (how many payments still rest on a guess)

## story.json

Everything is optional. A missing piece falls back to the engine's default.

```json
{
  "lines": {
    "payments": {"nice": "That is a payment on 290 of 365 days.", "savage": "Your thumb has a better attendance record than you do."},
    "top-apps": {"nice": "...", "savage": "..."}
  },
  "type": {
    "nice": {"title": "The <em>QR Regular</em>", "line": "Small, daily, mostly after dinner."},
    "savage": {"title": "Certified <em>QR Addict</em>", "line": "You would scan a QR to pay for a single toffee."}
  },
  "months": [
    {"month": "Jun", "title": "The Big Transfer", "fact": "₹15,000 moved in one go", "icon": "swap"},
    {"month": "Sep", "title": "Milk September", "fact": "13 Country Delight orders", "brand": "Country Delight"}
  ],
  "notes": {
    "Groceries": "The market is right there. You chose the app."
  }
}
```

- **`lines` keys** (card ids): `payments`, `money-out`, `top-apps`, `food-delivery`, `categories`, `late-nights`, `your-week`, `biggest-buy`, `months`, `streak`, `bill`. The quiz, the people card and the type card have their own wording. Only write lines for cards listed in `stats.json` → `cards`.
- **`type.*.title`** may wrap the key words in `<em>…</em>` to colour them. No other markup anywhere.
- **`months[].month`** is the three-letter month. `brand` must be a shop `name` from `labels.json`. `icon` is one of: any category name, `swap`, `cup`.
- **`notes`** show only in Savage mode, in red pen under that category on the bill. Keep each under about 60 characters.

The check in `build` fails when a line contains a number over 12 that is not in `stats.json` (15, 50 and 100 are allowed), when a Savage line names a person or a payee in a sensitive category, when a Savage line uses a word such as pharmacy, hospital, clinic, doctor, loan, EMI, debt, gambling, betting or donation, or when `notes` has a sensitive category. When it fails, the page is not rebuilt.
