#!/usr/bin/env python3
import argparse
import base64
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOK = json.loads((ROOT / "assets" / "brands.json").read_text(encoding="utf-8"))
SENSITIVE = set(BOOK["sensitive"])
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
KEEP = {"AM", "PM", "CA", "DM", "MW", "GK", "LLP", "PVT", "LTD", "IRCTC", "KFC", "PVR", "INOX", "HP", "BSNL", "ATM", "UPI"}


def key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def tidy(name):
    name = re.sub(r"^(M S|M/S\.?|MR|Mr|Mrs|MRS|Ms|MS)\s+", "", name).strip(" .")
    words = name.split()
    words = [w for i, w in enumerate(words) if i == 0 or w.lower() != words[i - 1].lower()]
    return " ".join(w.upper() if w.upper() in KEEP else w.capitalize() for w in words) or name


def inr(n):
    s = str(int(round(n)))
    if len(s) <= 3:
        return "₹" + s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return "₹" + ",".join(parts + [tail])


def clock(t):
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def day(d):
    return f"{d.day} {d.strftime('%b')}"


def read_pdf(path, password):
    try:
        import pdfplumber
    except ImportError:
        if os.environ.get("UPIWRAPPED_RETRY") != "1":
            os.environ["UPIWRAPPED_RETRY"] = "1"
            if shutil.which("uv"):
                os.execvp("uv", ["uv", "run", "-q", "--with", "pdfplumber", "python", *sys.argv])
            other = "/usr/bin/python3"
            if os.path.exists(other) and subprocess.run([other, "-c", "import pdfplumber"], capture_output=True).returncode == 0:
                os.execv(other, [other, *sys.argv])
        sys.exit("This step needs the pdfplumber package. Install it with: python3 -m pip install pdfplumber (if pip refuses on a Mac, use /usr/bin/python3 -m pip install --user pdfplumber and run the engine with /usr/bin/python3, or install uv).")
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    try:
        with pdfplumber.open(path, password=password or None) as pdf:
            return [(page.extract_text(x_tolerance=1.5) or "") for page in pdf.pages]
    except Exception as err:
        sys.exit(f"Could not open {Path(path).name} ({type(err).__name__}). If the PDF is locked, pass its password with --password.")


G_DATE = re.compile(r"^(\d{2})\s*([A-Za-z]{3,4}),\s*(\d{4})\s+(.*?)\s*₹\s*([\d,]+(?:\.\d+)?)$")
G_TIME = re.compile(r"^(\d{2}):(\d{2})\s*([AP]M)\s+UPI\s*Transaction\s*ID:\s*(\w+)")
G_KIND = re.compile(r"^(Paid\s*to|Received\s*from)\s*(.*)$", re.I)
G_ACCT = re.compile(r"^Paid\s*(?:by|to)\s*(.*)$", re.I)
G_SKIP = re.compile(r"^(Transaction statement|Date|Note:|received\.|Page|Transaction\s*statement\s*period)", re.I)


def parse_gpay(pages):
    rows, cur, header, you, stray = [], None, {}, [], []
    for page in pages:
        for line in page.splitlines():
            line = line.strip()
            m = G_DATE.match(line)
            if m:
                d, mon, y, detail, amt = m.groups()
                k = G_KIND.match(detail)
                cur = {"_d": f"{d} {mon[:3]} {y}", "kind": "received" if k and k.group(1).lower().startswith("rec") else "paid", "party": (k.group(2) if k else detail).strip(), "amount": float(amt.replace(",", ""))}
                rows.append(cur)
                continue
            m = G_TIME.match(line)
            if m and cur is not None and "t" not in cur:
                hh, mm, ap, txid = m.groups()
                cur["t"] = datetime.strptime(f"{cur.pop('_d')} {hh}:{mm} {ap}", "%d %b %Y %I:%M %p").strftime("%Y-%m-%dT%H:%M")
                cur["id"] = txid
                continue
            m = G_ACCT.match(line)
            if m and cur is not None and "account" not in cur and "t" in cur:
                cur["account"] = m.group(1).strip()
                continue
            if not header:
                both = re.findall(r"₹\s*([\d,]+(?:\.\d+)?)", line)
                if len(both) == 2 and "Sent" not in line:
                    header = {"sent": float(both[0].replace(",", "")), "received": float(both[1].replace(",", ""))}
                    continue
            m = re.match(r"^\d{10},\s*([A-Za-z0-9._+-]+)@", line)
            if m:
                you = [w for w in re.split(r"[^a-z]+", m.group(1).lower()) if len(w) > 2]
                continue
            if line and not G_SKIP.match(line) and "Sent Received" not in line:
                stray.append(line)
    rows = [r for r in rows if "t" in r]
    return rows, header, you, stray


def looks_like_gpay(pages):
    text = "\n".join(pages[:2])
    return bool(re.search(r"UPI\s*Transaction\s*ID", text)) and bool(re.search(r"Paid\s*(by|to)", text)) and bool(re.search(r"Transaction\s*statement", text, re.I))


def cmd_parse(a):
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    merged, seen, you, apps, checks, files = [], set(), [], set(), [], []
    for pdf in a.pdf:
        pages = read_pdf(pdf, a.password)
        if not looks_like_gpay(pages):
            (out / "statement.txt").write_text("\n\n".join(f"--- page {i + 1} ---\n{p}" for i, p in enumerate(pages)), encoding="utf-8")
            print(f"NOT RECOGNISED: {Path(pdf).name} is not in the Google Pay layout this engine reads.")
            print(f"Its text is saved to {out / 'statement.txt'} ({len(pages)} pages).")
            print("Follow references/statement-formats.md: write rows.json yourself from that text, then run `label`.")
            sys.exit(2)
        rows, header, who, stray = parse_gpay(pages)
        sent = round(sum(r["amount"] for r in rows if r["kind"] == "paid"), 2)
        got = round(sum(r["amount"] for r in rows if r["kind"] == "received"), 2)
        ok = bool(header) and abs(sent - header["sent"]) < 0.01 and abs(got - header["received"]) < 0.01 and not stray
        checks.append({"file": Path(pdf).name, "rows": len(rows), "sent": sent, "received": got, "printed": header, "match": ok, "unread_lines": len(stray)})
        print(f"{Path(pdf).name}: {len(rows)} rows, sent {sent}, received {got}, printed totals {header or 'not found'}, {'MATCH' if ok else 'MISMATCH'}, {len(stray)} unread lines")
        for line in stray[:8]:
            print("   unread:", line[:100])
        files.append(Path(pdf).name)
        you = you or who
        apps.add("Google Pay")
        for r in rows:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            merged.append(r)
    merged.sort(key=lambda r: r["t"])
    doc = {"app": " + ".join(sorted(apps)), "files": files, "checks": checks, "checked": all(c["match"] for c in checks), "you": you, "rows": merged}
    (out / "rows.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {out / 'rows.json'}: {len(merged)} rows from {merged[0]['t'][:10]} to {merged[-1]['t'][:10]}. Totals {'match the statement' if doc['checked'] else 'DO NOT match; do not build until this is fixed'}.")


def auto_label(rows, you):
    paid = [r for r in rows if r["kind"] == "paid"]
    got = {key(r["party"]) for r in rows if r["kind"] == "received"}
    agg = defaultdict(lambda: {"raw": set(), "count": 0, "total": 0.0})
    for r in paid:
        e = agg[key(r["party"])]
        e["raw"].add(r["party"])
        e["count"] += 1
        e["total"] += r["amount"]
    labels = {}
    for k, e in agg.items():
        raw = sorted(e["raw"])
        first = raw[0].split()[0].lower() if raw[0].split() else ""
        entry = {"raw": raw, "count": e["count"], "total": round(e["total"])}
        brand = next((b for b in BOOK["brands"] if re.search(b["match"], k)), None)
        word = next((w for w in BOOK["keywords"] if re.search(w["match"], k)), None)
        avg = e["total"] / e["count"]
        if you and first == you[0] and (len(raw[0].split()) <= 2 or re.search(r"bank|icici|hdfc|sbi|axis|kotak", k)):
            entry.update(name="You", category="Self transfer", type="self", guess=True, why="name matches the account holder")
        elif brand:
            entry.update(name=brand["name"], category=brand["category"], type="shop", guess=False, why="known brand")
            if brand.get("domain"):
                entry["domain"] = brand["domain"]
            if brand.get("tile"):
                entry["tile"] = brand["tile"]
        elif word:
            entry.update(name=tidy(raw[0]), category=word["category"], type="shop", guess=True, why="keyword in the name")
        elif re.search(r"privatelimited|pvtltd|llp$|limited$|associates|ventures|technologies|solutions|enterprises|traders|industries|india$|inc$", k):
            entry.update(name=tidy(raw[0]), category="Unsorted", type="shop", guess=True, why="company name, category unknown")
        elif k in got or e["total"] >= 2000 or (e["count"] >= 2 and avg >= 300):
            entry.update(name=tidy(raw[0]), category="People", type="person", guess=k not in got, why="money both ways" if k in got else "large or repeated amounts to a person's name")
        else:
            entry.update(name=tidy(raw[0]), category="Local vendors", type="vendor", guess=True, why="small or one-off payment to a person's name")
        labels[k] = entry
    inbound = defaultdict(lambda: {"raw": set(), "count": 0, "total": 0.0})
    for r in rows:
        if r["kind"] == "received" and key(r["party"]) not in labels:
            e = inbound[key(r["party"])]
            e["raw"].add(r["party"])
            e["count"] += 1
            e["total"] += r["amount"]
    for k, e in inbound.items():
        labels[k] = {"raw": sorted(e["raw"]), "count": 0, "total": 0, "received": e["count"], "received_total": round(e["total"]), "name": tidy(sorted(e["raw"])[0]), "category": "People", "type": "person", "guess": False, "why": "only sent you money"}
    return labels


def cmd_label(a):
    d = Path(a.dir)
    doc = json.loads((d / "rows.json").read_text(encoding="utf-8"))
    fresh = auto_label(doc["rows"], doc.get("you") or [])
    path = d / "labels.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for k, e in fresh.items():
        if k in old:
            keep = {f: old[k][f] for f in ("name", "category", "type", "domain", "tile", "guess", "why") if f in old[k]}
            e.update(keep)
            for gone in ("domain", "tile"):
                if gone in e and gone not in old[k]:
                    del e[gone]
    path.write_text(json.dumps(fresh, ensure_ascii=False, indent=1), encoding="utf-8")
    known = sum(1 for e in fresh.values() if not e["guess"])
    print(f"Wrote {path}: {len(fresh)} payees, {known} recognised, {len(fresh) - known} guessed.")
    print("Review the guesses below (biggest first). Edit name, category, type or domain in labels.json, set guess to false once sure.")
    print("type is one of: shop, vendor, person, self. Add a domain (like example.com) to fetch a shop's logo.")
    print(f"{'type':<7} {'category':<22} {'n':>3} {'total':>8}  key  (why)")
    hidden = 0
    for k, e in sorted(fresh.items(), key=lambda x: -x[1]["total"]):
        if not e["guess"]:
            continue
        if e["total"] >= a.min or e["count"] >= 4:
            print(f"{e['type']:<7} {e['category'][:21]:<22} {e['count']:>3} {e['total']:>8}  {k}  ({e['why']})")
        else:
            hidden += 1
    if hidden:
        print(f"{hidden} smaller guesses are not listed (under ₹{a.min} and fewer than 4 payments). Run with --min 0 to see every one.")


def png_width(data):
    return struct.unpack(">I", data[16:20])[0] if data[:8] == b"\x89PNG\r\n\x1a\n" else 0


def fetch_logos(domains, cache, offline):
    cache.mkdir(parents=True, exist_ok=True)
    out = {}
    if offline:
        return out
    for name, domain in domains.items():
        f = cache / (re.sub(r"[^a-z0-9.-]", "", domain.lower()) + ".png")
        if not f.exists() and not offline:
            try:
                req = urllib.request.Request(f"https://www.google.com/s2/favicons?domain={domain}&sz=128", headers={"User-Agent": "Mozilla/5.0"})
                f.write_bytes(urllib.request.urlopen(req, timeout=12).read())
            except Exception:
                continue
        if f.exists():
            data = f.read_bytes()
            if png_width(data) >= 48 and len(data) > 600:
                out[name] = "data:image/png;base64," + base64.b64encode(data).decode()
    return out


def group(rows, field="name"):
    amt, cnt = Counter(), Counter()
    for r in rows:
        amt[r[field]] += r["amount"]
        cnt[r[field]] += 1
    return [{"name": k, "amount": round(v), "count": cnt[k]} for k, v in amt.most_common()]


def compute(doc, labels):
    rows = [dict(r) for r in doc["rows"]]
    for r in rows:
        r["at"] = datetime.strptime(r["t"], "%Y-%m-%dT%H:%M")
        e = labels.get(key(r["party"]))
        if r["kind"] == "received":
            r.update(name=e["name"] if e and e["type"] in ("person", "self") else tidy(r["party"]), cat="Received", type="in", guess=False)
        else:
            r.update(name=e["name"], cat=e["category"], type=e["type"], guess=bool(e.get("guess")))
    paid = [r for r in rows if r["type"] != "in"]
    recv = [r for r in rows if r["type"] == "in"]
    spend = [r for r in paid if r["type"] in ("shop", "vendor")]
    shop_rows = [r for r in spend if r["type"] == "shop"]
    people_rows = [r for r in paid if r["type"] == "person"]
    selfs = [r for r in paid if r["type"] == "self"]
    tot = lambda rs: round(sum(r["amount"] for r in rs), 2)
    start, end = rows[0]["at"].date(), rows[-1]["at"].date()
    span = (end - start).days + 1
    by_day = defaultdict(lambda: [0, 0.0])
    for r in spend:
        by_day[r["at"].date()][0] += 1
        by_day[r["at"].date()][1] += r["amount"]
    active = {r["at"].date() for r in paid}
    days, run, best, d = [], 0, (0, start), start
    while d <= end:
        days.append({"d": d.isoformat(), "n": by_day[d][0], "a": round(by_day[d][1]), "on": d in active})
        run = run + 1 if d in active else 0
        if run > best[0]:
            best = (run, d)
        d += timedelta(days=1)
    run_from = best[1] - timedelta(days=best[0] - 1)
    variants = defaultdict(set)
    for r in paid:
        variants[r["name"]].add(r["party"])
    cat_of = {r["name"]: r["cat"] for r in spend}
    branded = {e["name"] for e in labels.values() if e["type"] == "shop" and (e.get("domain") or e.get("tile") or e.get("why") == "known brand")}
    shops = [dict(s, cat=cat_of[s["name"]], variants=len(variants[s["name"]]), brand=s["name"] in branded) for s in group(shop_rows)]
    apps = [s for s in shops if s["brand"]]
    cats = group(spend, "cat")
    months = []
    for m in sorted({r["at"].strftime("%Y-%m") for r in paid}):
        ms = [r for r in spend if r["at"].strftime("%Y-%m") == m]
        mp = [r for r in people_rows if r["at"].strftime("%Y-%m") == m]
        when = datetime.strptime(m, "%Y-%m")
        top_brand = next(iter(sorted((s for s in group([r for r in ms if r["name"] in branded])), key=lambda s: -s["count"])), None)
        top_cat = next(iter(group(ms, "cat")), None)
        entry = {"m": when.strftime("%b"), "month": MONTHS[when.month - 1], "spend": round(tot(ms)), "people": round(tot(mp)), "count": len(ms)}
        entry["topShops"] = sorted(group(ms), key=lambda x: -x["count"])[:4]
        entry["topCategories"] = group(ms, "cat")[:3]
        calm_month = [r for r in ms if r["cat"] not in SENSITIVE]
        if calm_month:
            top_pay = max(calm_month, key=lambda r: r["amount"])
            entry["biggest"] = {"name": top_pay["name"], "amount": round(top_pay["amount"]), "date": day(top_pay["at"])}
        if top_brand and top_brand["count"] >= 5:
            entry.update(title=f"{top_brand['name']} {entry['month']}", fact=f"{top_brand['count']} payments in one month", brand=top_brand["name"])
        elif top_cat:
            entry.update(title=f"{top_cat['name']} {entry['month']}", fact=f"{inr(top_cat['amount'])} on {top_cat['name'].lower()}", icon=top_cat["name"])
        else:
            entry.update(title=f"Quiet {entry['month']}", fact="No spending recorded", icon="Unsorted")
        months.append(entry)
    hours = [sum(1 for r in spend if r["at"].hour == h) for h in range(24)]
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    week = [{"d": n, "count": sum(1 for r in spend if r["at"].weekday() == i), "amount": round(sum(r["amount"] for r in spend if r["at"].weekday() == i))} for i, n in enumerate(names)]
    top_day = max(week, key=lambda w: w["amount"])
    late_key = lambda r: (r["at"].hour + (24 if r["at"].hour < 5 else 0)) * 60 + r["at"].minute
    late = [r for r in spend if late_key(r) >= 23 * 60]
    latest = max(late, key=late_key) if late else None
    calm = [r for r in shop_rows if r["cat"] not in SENSITIVE]
    big = max(calm, key=lambda r: r["amount"]) if calm else None
    big_day = max(days, key=lambda x: x["a"])
    people = group(people_rows)
    often = max(people, key=lambda p: p["count"]) if people else None
    received = group(recv)
    back = next((p for p in received if often and p["name"] == often["name"]), None)
    delivery = [r for r in spend if r["cat"] == "Food delivery"]
    small100 = sum(r["amount"] <= 100 for r in spend)
    small50 = [r for r in spend if r["amount"] <= 50]
    weekend = sum(w["amount"] for w in week[5:])
    total_spend = tot(spend) or 1
    if spend and small100 / len(spend) >= 0.4:
        kind = {"key": "regular", "nice": {"title": "The <em>QR Regular</em>", "line": "Small, daily payments. Your phone is the wallet."}, "savage": {"title": "Certified <em>QR Addict</em>", "line": "You would scan a QR to pay for a single toffee."}}
    elif len(delivery) / max(1, len(spend)) >= 0.2:
        kind = {"key": "doorstep", "nice": {"title": "The <em>Doorstep Diner</em>", "line": "Dinner usually arrives by scooter."}, "savage": {"title": "Kitchen <em>Tourist</em>", "line": "Your stove thinks you moved out."}}
    elif weekend / total_spend >= 0.45:
        kind = {"key": "weekend", "nice": {"title": "The <em>Weekend Spender</em>", "line": "Quiet weekdays, busy weekends."}, "savage": {"title": "Weekend <em>Millionaire</em>", "line": "Rich on Saturday, careful by Monday."}}
    elif len(late) / max(1, len(spend)) >= 0.1:
        kind = {"key": "owl", "nice": {"title": "The <em>Night Owl</em>", "line": "A lot of your paying happens after 11 PM."}, "savage": {"title": "Midnight <em>Menace</em>", "line": "Nothing good gets ordered after 11 PM, and yet."}}
    else:
        kind = {"key": "steady", "nice": {"title": "The <em>Steady Payer</em>", "line": "No big swings. Just regular payments."}, "savage": {"title": "Suspiciously <em>Sensible</em>", "line": "We looked for something to roast. You are boring with money."}}
    cards = ["start", "payments", "money-out"]
    if len(apps) >= 3:
        cards += ["quiz", "top-apps"]
    if len(delivery) >= 5:
        cards.append("food-delivery")
    cards.append("categories")
    if len(late) >= 3:
        cards.append("late-nights")
    cards.append("your-week")
    if big:
        cards.append("biggest-buy")
    if len(people) >= 2:
        cards.append("your-people")
    if len(months) >= 3:
        cards.append("months")
    if best[0] >= 5:
        cards.append("streak")
    cards += ["type", "bill", "all-cards"]
    vendors = group([r for r in spend if r["type"] == "vendor"])
    return {
        "period": {"from": f"{start.day} {start.strftime('%b %Y')}", "to": f"{end.day} {end.strftime('%b %Y')}", "label": (f"{start.strftime('%b')}–{end.strftime('%b %Y')}" if start.strftime("%b%Y") != end.strftime("%b%Y") else end.strftime("%b %Y")), "days": span, "app": doc.get("app", "UPI")},
        "checked": bool(doc.get("checked")),
        "totals": {"payments": len(paid), "spend": round(tot(spend)), "spendCount": len(spend), "people": round(tot(people_rows)), "peopleCount": len(people_rows), "self": round(tot(selfs)), "selfCount": len(selfs), "received": round(tot(recv)), "receivedCount": len(recv), "statementSent": round(tot(paid), 2), "payees": len({key(r["party"]) for r in paid}), "perDay": round(tot(spend) / span), "median": sorted(r["amount"] for r in spend)[len(spend) // 2] if spend else 0},
        "categories": cats, "shops": shops[:40], "apps": apps[:5], "visited": sorted(apps, key=lambda s: -s["count"])[:3],
        "vendors": vendors[:5], "vendorCount": len(vendors),
        "foods": sorted(group(delivery), key=lambda s: -s["count"])[:5], "delivery": {"count": len(delivery), "amount": round(tot(delivery)), "every": round(span / len(delivery), 1) if delivery else 0},
        "oftenPaid": [dict(s, type=next(r["type"] for r in spend if r["name"] == s["name"])) for s in sorted(group(spend), key=lambda s: -s["count"])[:8]],
        "people": people[:6], "peopleTotal": len(people), "often": often, "back": back, "receivedFrom": received[:6],
        "months": months, "hours": hours, "peakHour": hours.index(max(hours)) if spend else 0, "weekdays": week, "topDay": top_day, "early": sum(w["amount"] for w in week[:3]),
        "days": days, "streak": {"len": best[0], "from": day(run_from), "to": day(best[1]), "atStart": run_from == start}, "activeDays": len(active), "quietDays": span - len(active),
        "bigDay": {"date": day(datetime.fromisoformat(big_day["d"])), "amount": big_day["a"], "count": big_day["n"]},
        "bigBuy": {"name": big["name"], "amount": round(big["amount"]), "date": f"{big['at'].day} {big['at'].strftime('%b %Y')}", "time": clock(big["at"])} if big else None,
        "late": {"count": len(late), "amount": round(tot(late)), "time": clock(latest["at"]) if latest else "", "name": latest["name"] if latest else "", "vendor": bool(latest and latest["type"] == "vendor")},
        "small": {"u50": len(small50), "u50amount": round(tot(small50)), "u100": small100, "share100": round(small100 / len(spend) * 100) if spend else 0},
        "chai": round(tot(spend) / BOOK["constants"]["chaiPrice"]), "constants": BOOK["constants"], "type": kind, "cards": cards, "storyCards": len(cards) - 2,
        "merged": [{"name": n, "variants": sorted(v)} for n, v in variants.items() if len(v) > 1],
        "guesses": {"rows": sum(1 for r in paid if r["guess"]), "unsorted": next((c for c in cats if c["name"] == "Unsorted"), None)},
        "rows": [{"t": r["t"], "name": r["name"], "raw": r["party"], "cat": r["cat"], "type": r["type"], "amount": r["amount"], "guess": r["guess"]} for r in rows],
    }


def numbers(value, bag):
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        bag.add(int(round(value)))
        bag.add(int(value))
    elif isinstance(value, dict):
        for v in value.values():
            numbers(v, bag)
    elif isinstance(value, list):
        for v in value:
            numbers(v, bag)
    elif isinstance(value, str):
        for m in re.findall(r"\d[\d,]*(?:\.\d+)?", value):
            bag.add(int(float(m.replace(",", ""))))


def check_story(story, data, labels):
    bag = set()
    numbers({k: v for k, v in data.items() if k != "rows"}, bag)
    off_limits = {e["name"].lower() for e in labels.values() if e["type"] == "person" or e["category"] in SENSITIVE}
    touchy = re.compile(r"\b(" + "|".join(BOOK["touchy_words"]) + r")s?\b", re.I)
    problems = []

    def visit(where, text, savage):
        for m in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
            n = int(float(m.replace(",", "")))
            if n > 12 and n not in bag and not 1990 <= n <= 2100:
                problems.append(f"{where}: the number {m} is not in stats.json")
        if savage:
            for name in off_limits:
                if len(name) > 3 and name in text.lower():
                    problems.append(f"{where}: a Savage line names '{name}', which is a person or a payee in a sensitive category")
            hit = touchy.search(text)
            if hit:
                problems.append(f"{where}: a Savage line uses the word '{hit.group(0)}'; no jokes about health, loans, gambling or donations")

    for card, pair in (story.get("lines") or {}).items():
        for mode, text in pair.items():
            visit(f"lines.{card}.{mode}", text, mode == "savage")
    for mode, t in (story.get("type") or {}).items():
        visit(f"type.{mode}", t.get("title", "") + " " + t.get("line", ""), mode == "savage")
    for i, m in enumerate(story.get("months") or []):
        visit(f"months[{i}]", m.get("title", "") + " " + m.get("fact", ""), False)
    for cat, text in (story.get("notes") or {}).items():
        visit(f"notes.{cat}", text, cat in SENSITIVE)
        if cat in SENSITIVE:
            problems.append(f"notes.{cat}: no red-pen notes on sensitive categories")
    return problems


def build(d, offline=False, force=False):
    doc = json.loads((d / "rows.json").read_text(encoding="utf-8"))
    lp = d / "labels.json"
    labels = json.loads(lp.read_text(encoding="utf-8")) if lp.exists() else auto_label(doc["rows"], doc.get("you") or [])
    for k, e in auto_label(doc["rows"], doc.get("you") or []).items():
        labels.setdefault(k, e)
    data = compute(doc, labels)
    (d / "stats.json").write_text(json.dumps({k: v for k, v in data.items() if k not in ("rows", "days")}, ensure_ascii=False, indent=1), encoding="utf-8")
    sp = d / "story.json"
    story = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    problems = check_story(story, data, labels) if story else []
    for p in problems:
        print("STORY CHECK:", p)
    if problems and not force:
        sys.exit("story.json has lines that fail the check. The page was NOT rebuilt (stats.json is fresh, upi-wrapped.html is unchanged). Fix the lines and build again.")
    data["story"] = story
    used = {s["name"] for part in ("apps", "visited", "foods", "oftenPaid") for s in data[part]} | {m.get("brand") for m in data["months"]} | {m.get("brand") for m in story.get("months") or []}
    domains = {e["name"]: e["domain"] for e in labels.values() if e.get("domain") and e["name"] in used}
    data["logos"] = fetch_logos(domains, d / "logos", offline)
    data["tiles"] = {e["name"]: e["tile"] for e in labels.values() if e.get("tile")}
    page = (ROOT / "assets" / "template.html").read_text(encoding="utf-8").replace("/*__DATA__*/", "window.WRAPPED = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";")
    out = d / "upi-wrapped.html"
    out.write_text(page, encoding="utf-8")
    t = data["totals"]
    print(f"Built {out}")
    print(f"{data['period']['from']} to {data['period']['to']} ({data['period']['days']} days), {t['payments']} payments, {inr(t['spend'])} spent, {inr(t['people'])} sent to people.")
    print(f"Story cards: {data['storyCards']} ({', '.join(c for c in data['cards'] if c not in ('start', 'all-cards'))}), plus the start screen and the summary page.")
    missing = sorted(n for n in domains if n not in data["logos"])
    print(f"Logos: {len(data['logos'])} of the {len(domains)} brands shown with a logo{' (offline, none fetched)' if offline else ''}. Story: {'custom lines from story.json' if story else 'default lines (no story.json yet)'}.")
    plain = [n for n in missing if n not in data["tiles"]]
    if plain and not offline:
        print("No usable icon for: " + ", ".join(plain) + ". They show as plain initials; add a tile (bg, fg, txt) in labels.json to style them.")
    if not data["checked"]:
        print("WARNING: the statement's printed totals were not confirmed for this data.")
    return out


def cmd_build(a):
    build(Path(a.dir), a.offline, a.force)


def cmd_demo(a):
    src, d = ROOT / "examples" / "demo", Path(a.dir)
    d.mkdir(parents=True, exist_ok=True)
    for f in ("rows.json", "labels.json", "story.json"):
        if (src / f).exists():
            (d / f).write_text((src / f).read_text(encoding="utf-8"), encoding="utf-8")
    build(d, a.offline, False)


def main():
    p = argparse.ArgumentParser(description="UPI Wrapped engine")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("parse", help="read statement PDFs into rows.json")
    s.add_argument("pdf", nargs="+")
    s.add_argument("--dir", required=True)
    s.add_argument("--password")
    s.set_defaults(fn=cmd_parse)
    s = sub.add_parser("label", help="guess a label for every payee and list the guesses")
    s.add_argument("--dir", required=True)
    s.add_argument("--min", type=int, default=300)
    s.set_defaults(fn=cmd_label)
    s = sub.add_parser("build", help="compute stats, fetch logos, check the story and write the page")
    s.add_argument("--dir", required=True)
    s.add_argument("--offline", action="store_true")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_build)
    s = sub.add_parser("demo", help="build the page from the made-up example")
    s.add_argument("--dir", required=True)
    s.add_argument("--offline", action="store_true")
    s.set_defaults(fn=cmd_demo)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
