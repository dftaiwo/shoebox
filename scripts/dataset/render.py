"""Render spec.py's receipts as photos, screenshots and .eml files.

    uv run --no-project --with playwright==1.55.0 --with pillow==13.0.0 \
        python scripts/dataset/render.py

Writes data/inbox/<id>.<jpg|png|eml> and data/truth.json. The photos are
renders made to look photographed (skew, shadow, faded thermal print);
nothing here is a real receipt.
"""

import html
import json
import random
import re
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
from playwright.sync_api import sync_playwright

from spec import Receipt, build

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "inbox"
ME = "Femi <femi@example.com>"
INBOUND = "receipts@shoebox.example"

SYMBOL = {"Kola Fresh Market": "N", "Brew & Co. Coffee": "₦",
          "Mama Tee's Kitchen": "NGN ", "Ovia Fuel": "N",
          "Ivy Lane Pharmacy": "₦", "Inkwell Office Supplies": "N",
          "Thameside Café": "£", "Larder & Loaf": "£"}
DATE_FMT = {"Kola Fresh Market": "%d/%m/%Y %H:%M",
            "Brew & Co. Coffee": "%d-%b-%Y %H:%M",
            "Mama Tee's Kitchen": "%d/%m/%y %H:%M",
            "Ovia Fuel": "%d/%m/%Y %H:%M:%S",
            "Ivy Lane Pharmacy": "%d.%m.%Y %H:%M",
            "Inkwell Office Supplies": "%d/%m/%Y",
            "Thameside Café": "%d/%m/%y %H:%M",
            "Larder & Loaf": "%d/%m/%Y %H:%M"}


def when(r: Receipt) -> datetime:
    return datetime.fromisoformat(f"{r.date}T{r.time}")


def num(x: float, dp: int = 2) -> str:
    return f"{x:,.{dp}f}"


def cur(r: Receipt, x: float) -> str:
    sym = {"NGN": "₦", "GBP": "£", "USD": "$"}[r.currency]
    return f"{sym}{num(x, 0 if r.currency == 'NGN' else 2)}"


# --- paper receipts ---------------------------------------------------------

THERMAL_CSS = """
body{margin:0;background:#fff}
#r{width:290px;padding:22px 16px 30px;font:13.5px/1.35 'Courier New',monospace;
   color:#222;background:#fff}
.c{text-align:center}.b{font-weight:bold}.big{font-size:17px}
.row{display:flex;justify-content:space-between;gap:8px}
.row span:first-child{flex:1}.hr{border-top:1px dashed #444;margin:7px 0}
"""


def row(left: str, right: str, cls: str = "") -> str:
    return (f'<div class="row {cls}"><span>{html.escape(left)}</span>'
            f"<span>{html.escape(right)}</span></div>")


def thermal_html(r: Receipt, rng: random.Random) -> str:
    sym = SYMBOL[r.merchant]
    m = lambda x: f"{sym}{num(x)}"  # noqa: E731
    stamp = when(r).strftime(DATE_FMT[r.merchant])
    lines = [f'<div class="c b big">{html.escape(r.merchant.upper())}</div>',
             f'<div class="c">{html.escape(r.location)}</div>']
    if r.currency == "NGN":
        lines.append(f'<div class="c">TIN: {rng.randint(10**7, 10**8)}-0001'
                     "</div>")
    else:
        lines.append(f'<div class="c">VAT No. GB {rng.randint(10**8, 10**9)}'
                     "</div>")
    lines += ['<div class="hr"></div>',
              row(f"Date: {stamp}", f"#{rng.randint(1000, 9999)}"),
              row(f"Till {rng.randint(1, 6)}", f"Cashier: "
                  f"{rng.choice(['Ada', 'Tunde', 'Bisi', 'Sam', 'Priya'])}"),
              '<div class="hr"></div>']
    if r.kind == "fuel":
        it = r.items[0]
        lines += [row(f"PUMP {r.extra['pump']:02d}", "PMS"),
                  row(f"{it.quantity:.2f} L @ {num(it.unit_price)}",
                      m(it.amount))]
    else:
        for it in r.items:
            q = int(it.quantity)
            lines.append(row(f"{q} x {it.description}", m(it.amount)))
            if q > 1:
                lines.append(row(f"    @ {num(it.unit_price)}", ""))
    lines += ['<div class="hr"></div>', row("SUBTOTAL", m(r.subtotal))]
    for label, amt in r.tax_lines():
        label = f"{label} (incl.)" if r.tax_included else label
        lines.append(row(label, m(amt)))
    if r.service:
        lines.append(row(r.service[0], m(r.tip)))
    lines += [row("TOTAL", m(r.total), "b big"), '<div class="hr"></div>']
    pay = {"card": f"CARD  **** **** **** {rng.randint(1000, 9999)}",
           "cash": "CASH", "transfer": "BANK TRANSFER"}[r.payment]
    lines += [row(pay, m(r.total)), '<div class="hr"></div>',
              '<div class="c">THANK YOU FOR SHOPPING WITH US</div>',
              '<div class="c">Goods sold are not returnable</div>'
              if r.currency == "NGN" else
              '<div class="c">Please come again</div>']
    return f"<style>{THERMAL_CSS}</style><div id='r'>{''.join(lines)}</div>"


def photograph(png: Path, out: Path, rng: random.Random) -> None:
    """Make a flat render look like a phone photo of a paper receipt."""
    rec = Image.open(png).convert("RGB")
    w, h = rec.size
    paper = Image.new("RGB", (w, h), (247, 243, 233))
    rec = ImageChops.multiply(rec, paper)
    # Thermal print fades unevenly: lighter toward one end.
    fade = Image.linear_gradient("L").resize((w, h))
    if rng.random() < 0.5:
        fade = ImageOps.flip(fade)
    fade = fade.point(lambda v: int(v * rng.uniform(0.25, 0.55)))
    rec = Image.composite(paper, rec, fade)
    # A fold crease.
    d = ImageDraw.Draw(rec)
    y = int(h * rng.uniform(0.35, 0.65))
    d.line([(0, y), (w, y + rng.randint(-8, 8))], fill=(222, 218, 208),
           width=3)
    # Lay it on a table, rotated, with a soft shadow.
    W, H = int(w * 1.45), int(h * 1.18)
    table = Image.effect_noise((W, H), 28).convert("RGB")
    tone = rng.choice([(122, 92, 66), (88, 86, 82), (160, 140, 118)])
    table = ImageChops.multiply(table.point(lambda v: 150 + v // 3),
                                Image.new("RGB", (W, H), tone))
    angle = rng.uniform(-6, 6)
    mask = Image.new("L", (w, h), 255).rotate(angle, expand=True)
    rot = rec.rotate(angle, expand=True, fillcolor=(0, 0, 0))
    x0, y0 = (W - rot.width) // 2, (H - rot.height) // 2
    shadow = Image.new("L", (W, H), 0)
    shadow.paste(mask, (x0 + 14, y0 + 18))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    table = Image.composite(Image.new("RGB", (W, H), (30, 26, 22)), table,
                            shadow.point(lambda v: v * 0.55))
    table.paste(rot, (x0, y0), mask)
    # Phone held at a slight angle: a mild perspective warp.
    k = rng.uniform(0.02, 0.05) * W
    # QUAD corners: upper-left, lower-left, lower-right, upper-right.
    quad = (k, 0, 0, H - k * 0.2, W, H, W - k * 0.3, k * 0.4)
    table = table.transform((W, H), Image.Transform.QUAD, quad,
                            Image.Resampling.BICUBIC)
    # Uneven room light.
    light = Image.radial_gradient("L").resize((W, H)).point(
        lambda v: int(v * 0.45))
    table = Image.composite(Image.new("RGB", (W, H), (20, 18, 15)), table,
                            light)
    table = table.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 0.9)))
    table.thumbnail((1100, 1700))
    table.save(out, "JPEG", quality=80)


# --- app screenshots ---------------------------------------------------------

PHONE_CSS = """
body{margin:0;font:15px/1.4 -apple-system,'Helvetica Neue',Helvetica,sans-serif;
     background:#f4f5f7;color:#16181d;width:390px;min-height:844px}
.sb{display:flex;justify-content:space-between;padding:14px 26px 8px;
    font-weight:600;font-size:15px}
.top{padding:10px 20px 18px;color:#fff}.top h1{margin:6px 0 0;font-size:22px}
.card{background:#fff;margin:14px 16px;border-radius:14px;padding:16px 18px;
      box-shadow:0 1px 3px rgba(0,0,0,.08)}
.row{display:flex;justify-content:space-between;padding:7px 0}
.row span:first-child{color:#5b6170}.tot{font-weight:700;font-size:18px;
    border-top:1px solid #e6e8ec;margin-top:6px;padding-top:12px}
.tot span:first-child{color:#16181d}
.muted{color:#7a8090;font-size:13px}.amt{font-size:34px;font-weight:700}
.map{height:150px;margin:14px 16px;border-radius:14px;
     background:linear-gradient(135deg,#dfe8d8 0 30%,#cfdbe8 30% 60%,#e9e4d6 60%)}
"""


def prow(left: str, right: str, cls: str = "") -> str:
    return (f'<div class="row {cls}"><span>{html.escape(left)}</span>'
            f"<span>{html.escape(right)}</span></div>")


def phone(top_color: str, title: str, sub: str, body: str) -> str:
    return (f"<style>{PHONE_CSS}</style><div class='sb'><span>9:41</span>"
            "<span>5G ▮▮▮ 82%</span></div>"
            f"<div class='top' style='background:{top_color}'>"
            f"<div class='muted' style='color:#ffffffcc'>{sub}</div>"
            f"<h1>{html.escape(title)}</h1></div>{body}")


def screen_html(r: Receipt, rng: random.Random) -> str:
    t = when(r)
    stamp = t.strftime("%-d %b %Y, %-I:%M %p")
    if r.kind == "ride":
        fare, fee = r.items
        body = (f"<div class='map'></div><div class='card'>"
                f"<div class='muted'>{stamp}</div>"
                f"<div style='margin:8px 0'>● {r.extra['from']}<br>"
                f"■ {r.extra['to']}</div></div><div class='card'>"
                + prow("Trip fare", cur(r, fare.amount))
                + prow("Booking fee", cur(r, fee.amount))
                + prow("Total", cur(r, r.total), "tot")
                + prow("Paid with", f"Visa •• {rng.randint(1000, 9999)}")
                + "</div>")
        return phone("#1d7a5f", "Your trip receipt", "Zuma Ride", body)
    if r.kind == "cab_uk":
        body = (f"<div class='map'></div><div class='card'>"
                f"<div class='muted'>{stamp}</div>"
                f"<div style='margin:8px 0'>From {r.extra['from']}<br>"
                f"To {r.extra['to']}</div>"
                + prow("Fare", cur(r, r.total), "tot")
                + prow("Card", f"Mastercard •• {rng.randint(1000, 9999)}")
                + "</div>")
        return phone("#222a3a", "Thanks for riding", "Capital Cabs", body)
    if r.kind == "token":
        (label, vat), = r.tax_lines()
        body = ("<div class='card'><div class='muted'>Amount</div>"
                f"<div class='amt'>{cur(r, r.total)}</div>"
                f"<div class='muted'>{stamp}</div></div><div class='card'>"
                + prow("Biller", "Lumen Power (prepaid)")
                + prow("Meter no.", r.extra["meter"])
                + prow("Units", f"{r.total / 225:.1f} kWh")
                + prow(f"{label} (incl.)", cur(r, vat))
                + prow("Token", " ".join(re.findall(".{4}",
                                                    r.extra["token"])))
                + prow("Status", "Successful") + "</div>")
        return phone("#4b2a8c", "Bill payment", "Tidal Bank", body)
    if r.kind == "bank_alert":
        body = ("<div class='card'><div class='muted'>Debit</div>"
                f"<div class='amt' style='color:#b42318'>-{cur(r, r.total)}"
                f"</div><div class='muted'>{stamp}</div></div>"
                "<div class='card'>"
                + prow("Narration", "")
                + f"<div style='margin-bottom:8px'>{r.extra['narration']}"
                "</div>"
                + prow("Channel", "POS")
                + prow("Card", f"Debit •• {rng.randint(1000, 9999)}")
                + prow("Reference", f"{rng.randint(10**11, 10**12)}")
                + prow("Balance", cur(r, rng.randint(180000, 900000)))
                + "</div>")
        return phone("#4b2a8c", "Transaction details", "Tidal Bank", body)
    if r.kind == "cinema":
        tickets, combo = r.items
        body = (f"<div class='card'><b>The Long Harmattan</b>"
                f"<div class='muted'>{t.strftime('%a %-d %b %Y')} · "
                f"{t.strftime('%-I:%M %p')} · Screen 3 · Seats F7, F8</div>"
                "</div><div class='card'>"
                + prow(f"{int(tickets.quantity)} × Standard",
                       cur(r, tickets.amount))
                + prow("Popcorn & drink combo", cur(r, combo.amount))
                + prow("Total paid", cur(r, r.total), "tot")
                + f"<div class='muted'>Booking ref MS-{rng.randint(10**5, 10**6)}"
                "</div></div>")
        return phone("#8c1d40", "Booking confirmed", "Marina Screens", body)
    raise ValueError(r.kind)


# --- emails -----------------------------------------------------------------

def table(r: Receipt, rows: list[tuple[str, str]], bold_last=True) -> str:
    cells = "".join(
        f"<tr><td style='padding:6px 0'>{html.escape(a)}</td>"
        f"<td style='padding:6px 0;text-align:right'>{html.escape(b)}</td></tr>"
        for a, b in rows)
    return (f"<table style='width:100%;border-collapse:collapse;"
            f"font:14px Arial,sans-serif'>{cells}</table>")


def email_parts(r: Receipt, rng: random.Random):
    """Return (from, subject, html, attachments) of the original email."""
    t = when(r)
    long_date = t.strftime("%A, %-d %B %Y")
    if r.kind == "bluecart":
        rows = [(f"{i.description}", cur(r, i.amount)) for i in r.items]
        rows.append(("Order total", cur(r, r.total)))
        body = (f"<h2 style='color:#1f4fd1'>Thanks for your order!</h2>"
                f"<p>Order {r.extra['order']} was placed on {long_date} "
                f"at {t.strftime('%-I:%M %p')}.</p>" + table(r, rows)
                + "<p>Paid with Verve card ending 4417.</p>"
                "<p style='color:#888;font-size:12px'>Bluecart Retail Ltd, "
                "Lagos. You received this because you shopped with us.</p>")
        return ("Bluecart <orders@bluecart.example>",
                f"Your Bluecart order {r.extra['order']}", body, [])
    if r.kind == "promo":
        body = ("<h1 style='color:#1f4fd1'>20% off everything this weekend"
                "</h1><p>Use code WEEKEND20 at checkout. Earbuds from "
                "₦51,200, kettles from ₦19,920. Ends Sunday.</p>"
                "<p><a href='https://bluecart.example/sale'>Shop the sale"
                "</a></p>")
        return ("Bluecart <deals@bluecart.example>",
                "🔥 20% off everything, this weekend only", body, [])
    if r.kind == "streamly":
        (label, vat), = r.tax_lines()
        rows = [("Plan", "Premium (monthly)"),
                ("Billing date", t.strftime("%-d %B %Y")),
                (f"Includes {label}", cur(r, vat)),
                ("Amount charged", cur(r, r.total))]
        body = ("<h2>Your Streamly receipt</h2>" + table(r, rows)
                + "<p>Charged to Mastercard •••• 9038.</p>")
        return ("Streamly <billing@streamly.example>",
                f"Your Streamly receipt for {t.strftime('%B %Y')}", body, [])
    if r.kind == "fibrelink":
        (label, vat), = r.tax_lines()
        rows = [(r.items[0].description, cur(r, r.subtotal)),
                (label, cur(r, vat)), ("Total paid", cur(r, r.total))]
        body = (f"<h2>Payment received, thank you</h2>"
                f"<p>Invoice {r.extra['invoice']} · Paid {long_date}</p>"
                + table(r, rows)
                + "<p>Auto-pay, Visa ending 2260. Account 77-4410-002.</p>")
        return ("Fibrelink Billing <billing@fibrelink.example>",
                f"Receipt for invoice {r.extra['invoice']}", body, [])
    if r.kind == "northpeak":
        rows = [("Date paid", r.extra["us_date"]),
                (r.items[0].description, f"${num(r.subtotal)}"),
                ("Sales tax", "$0.00"), ("Total", f"${num(r.total)} USD")]
        body = ("<h2>Receipt from Northpeak Software, Inc.</h2>"
                + table(r, rows) + "<p>Amex ending 1009. Questions? "
                "billing@northpeak.example · Portland, OR 97209</p>")
        return ("Northpeak Software <receipts@northpeak.example>",
                f"Your receipt from Northpeak Software #{rng.randint(1000, 9999)}"
                "-" + str(rng.randint(1000, 9999)), body, [])
    if r.kind == "okra":
        text = (f"Hello Femi,\n\nThanks for buying from Okra Books on "
                f"{t.strftime('%-d/%-m/%Y')}.\n\n"
                + "\n".join(f"  {i.description:<34}{cur(r, i.amount):>12}"
                            for i in r.items)
                + f"\n  {'TOTAL':<34}{cur(r, r.total):>12}\n\n"
                "Paid by bank transfer. Pick up at our Surulere shop or we"
                " deliver within Lagos.\n\nOkra Books")
        return ("Okra Books <hello@okrabooks.example>",
                "Your Okra Books purchase", None, [], text)
    if r.kind in ("skyward", "hotel"):
        return pdf_email(r, rng)
    raise ValueError(r.kind)


def pdf_email(r: Receipt, rng: random.Random):
    t = when(r)
    if r.kind == "skyward":
        fare, taxes = r.items
        doc = (f"<h1 style='color:#0b3d91'>Skyward Air</h1>"
               f"<h2>E-ticket receipt</h2><p>Booking reference "
               f"<b>{r.extra['pnr']}</b> · Issued {t.strftime('%d %b %Y')}"
               "</p><p>Passenger: TAIWO/FEMI MR<br>LOS → LHR 11 OCT 2026 "
               "SK 101<br>LHR → LOS 17 OCT 2026 SK 102</p>"
               + table(r, [("Fare", cur(r, fare.amount)),
                           ("Taxes, fees and charges", cur(r, taxes.amount)),
                           ("Total paid", cur(r, r.total))])
               + "<p>Form of payment: Visa XXXX6631</p>")
        return ("Skyward Air <eticket@skywardair.example>",
                f"Your e-ticket receipt {r.extra['pnr']}",
                "<p>Dear passenger, your e-ticket receipt is attached."
                "</p>", [(f"eticket-{r.extra['pnr']}.html", doc)])
    room, breakfast = r.items
    (label, vat), = r.tax_lines()
    doc = ("<h1 style='font-family:Georgia'>Hollow Oak Hotel</h1>"
           "<p>9 Park Street, London SE1 · VAT GB 284 1170 33</p>"
           f"<h2>Invoice {r.extra['invoice']}</h2>"
           f"<p>Guest: Mr F Taiwo<br>Arrival {r.extra['arrive']} · "
           f"Departure {r.extra['depart']}<br>Invoice date "
           f"{t.strftime('%d/%m/%Y')}</p>"
           + table(r, [(f"Classic double room × {int(room.quantity)} "
                        "nights", cur(r, room.amount)),
                       (f"Breakfast × {int(breakfast.quantity)}",
                        cur(r, breakfast.amount)),
                       ("Total (incl. VAT)", cur(r, r.total)),
                       (f"of which {label}", cur(r, vat)),
                       ("Paid, Visa ending 6631", cur(r, r.total))]))
    return ("Hollow Oak Hotel <frontdesk@hollowoak.example>",
            f"Your invoice {r.extra['invoice']}",
            "<p>Thank you for staying with us. Your invoice is attached."
            "</p>", [(f"invoice-{r.extra['invoice']}.html", doc)])


def to_text(markup: str) -> str:
    text = re.sub(r"<(br|/p|/tr|/h\d)[^>]*>", "\n", markup)
    text = re.sub(r"</td>", "  ", text)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def build_eml(r: Receipt, rng: random.Random, pdfs: dict) -> bytes:
    parts = email_parts(r, rng)
    sender, subject, body, attachments = parts[:4]
    plain = parts[4] if len(parts) > 4 else None
    t = when(r)
    msg = EmailMessage()
    if r.extra.get("auto_forward"):
        # Gmail auto-forwarding keeps the original headers.
        msg["From"], msg["To"], msg["Subject"] = sender, ME, subject
        msg["Date"] = format_datetime(t.astimezone())
        msg["X-Forwarded-To"] = INBOUND
        msg["X-Forwarded-For"] = f"femi@example.com {INBOUND}"
        head_html, head_text = "", ""
    else:
        sent = t + timedelta(days=r.extra["forward_days"],
                             hours=rng.randint(1, 9))
        msg["From"], msg["To"] = ME, INBOUND
        msg["Subject"] = f"Fwd: {subject}"
        msg["Date"] = format_datetime(sent.astimezone())
        orig = t.strftime("%a, %-d %b %Y at %H:%M")
        head_text = ("---------- Forwarded message ---------\n"
                     f"From: {sender}\nDate: {orig}\nSubject: {subject}\n"
                     f"To: {ME}\n\n")
        head_html = (f"<div dir='ltr'><br><br><div>---------- Forwarded "
                     f"message ---------<br>From: {html.escape(sender)}<br>"
                     f"Date: {orig}<br>Subject: {html.escape(subject)}<br>"
                     f"To: {html.escape(ME)}<br></div><br><br>")
    msg["Message-ID"] = f"<{r.id}.{rng.randint(10**8, 10**9)}@mail.example>"
    if body is None:
        msg.set_content(head_text + plain)
    else:
        msg.set_content(head_text + to_text(body))
        msg.add_alternative(f"<html><body>{head_html}{body}</body></html>",
                            subtype="html")
    for name, _ in attachments:
        pdf = pdfs[name]
        msg.add_attachment(pdf, maintype="application", subtype="pdf",
                           filename=name.replace(".html", ".pdf"))
    return bytes(msg)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / "data" / ".render"
    tmp.mkdir(exist_ok=True)
    receipts = build()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(device_scale_factor=2,
                                viewport={"width": 390, "height": 844})
        for r in receipts:
            rng = random.Random(r.id)
            if r.source == "photo":
                page.set_content(thermal_html(r, rng))
                flat = tmp / f"{r.id}.png"
                page.locator("#r").screenshot(path=flat)
                photograph(flat, OUT / f"{r.id}.jpg", rng)
                r.extra["file"] = f"{r.id}.jpg"
            elif r.source == "screenshot":
                page.set_content(screen_html(r, rng))
                page.screenshot(path=OUT / f"{r.id}.png")
                r.extra["file"] = f"{r.id}.png"
            else:
                pdfs = {}
                for name, doc in email_parts(r, random.Random(r.id))[3]:
                    page.set_content(
                        f"<body style='font:14px Arial;padding:30px'>{doc}"
                        "</body>")
                    pdfs[name] = page.pdf(format="A4")
                (OUT / f"{r.id}.eml").write_bytes(build_eml(r, rng, pdfs))
                r.extra["file"] = f"{r.id}.eml"
        browser.close()
    truth = [r.truth() for r in receipts]
    (ROOT / "data" / "truth.json").write_text(
        json.dumps(truth, indent=1, ensure_ascii=False) + "\n")
    counts = {}
    for r in receipts:
        counts[r.source] = counts.get(r.source, 0) + 1
    print(f"{len(receipts)} receipts: {counts}")


if __name__ == "__main__":
    main()
