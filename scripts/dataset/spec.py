"""The synthetic receipts, with the correct answer for every field.

Everything here is fictional: merchants, addresses, card numbers, people.
Each receipt is rendered by render.py as a phone photo, an app screenshot
or a forwarded email, and truth.json keeps what a perfect extraction
would return, so extraction can be scored rather than eyeballed.
"""

import random
from dataclasses import asdict, dataclass, field

CATEGORIES = (
    "groceries", "dining", "transport", "fuel", "utilities", "health",
    "shopping", "travel", "entertainment", "office",
)


@dataclass
class Item:
    description: str
    quantity: float
    unit_price: float

    @property
    def amount(self) -> float:
        return round(self.quantity * self.unit_price, 2)


@dataclass
class Receipt:
    id: str
    kind: str  # template name in render.py
    source: str  # photo | screenshot | email
    merchant: str
    location: str
    date: str  # ISO; the receipt's own date, never the email's
    time: str
    currency: str
    category: str
    items: list[Item]
    payment: str  # card | cash | transfer | wallet
    taxes: list[tuple[str, float]] = field(default_factory=list)
    tax_included: bool = False
    service: tuple[str, float] | None = None
    is_receipt: bool = True
    duplicate_of: str | None = None
    extra: dict = field(default_factory=dict)

    def money(self, x: float) -> float:
        return round(x) if self.currency == "NGN" else round(x, 2)

    @property
    def subtotal(self) -> float:
        return self.money(sum(i.amount for i in self.items))

    def tax_lines(self) -> list[tuple[str, float]]:
        lines = []
        for label, rate in self.taxes:
            if self.tax_included:
                amt = self.subtotal - self.subtotal / (1 + rate)
            else:
                amt = self.subtotal * rate
            lines.append((label, self.money(amt)))
        return lines

    @property
    def tax(self) -> float:
        return self.money(sum(a for _, a in self.tax_lines()))

    @property
    def tip(self) -> float:
        return self.money(self.subtotal * self.service[1]) if self.service else 0

    @property
    def total(self) -> float:
        added = 0 if self.tax_included else self.tax
        return self.money(self.subtotal + added + self.tip)

    def truth(self) -> dict:
        d = asdict(self)
        d["items"] = [
            {"description": i.description, "quantity": i.quantity,
             "amount": i.amount}
            for i in self.items
        ]
        d.update(subtotal=self.subtotal, tax=self.tax, tip=self.tip,
                 total=self.total)
        return d


# --- item menus -----------------------------------------------------------

KOLA = [("Mama Gold Rice 5kg", 14500), ("Tomatoes (basket, small)", 6000),
        ("Eggs, crate of 30", 5200), ("Peak Milk tin 380g", 1850),
        ("Indomie Chicken x40", 11200), ("Agege Bread", 1800),
        ("Plantain (bunch)", 3500), ("Kings Groundnut Oil 2L", 7900),
        ("Golden Penny Spaghetti", 1150), ("Onions 1kg", 1600),
        ("Titus Sardines", 1250), ("Bottled Water x12", 3600)]
BREW = [("Flat White", 4500), ("Cappuccino", 4200), ("Iced Latte", 4800),
        ("Butter Croissant", 3800), ("Banana Bread", 3000),
        ("Chicken Wrap", 7500)]
MAMA_TEE = [("Jollof Rice & Chicken", 6500), ("Pounded Yam & Egusi", 7000),
            ("Fried Plantain", 2000), ("Peppered Snail", 9500),
            ("Chapman", 3500), ("Zobo (bottle)", 1500), ("Water 75cl", 500)]
IVY = [("Paracetamol 500mg x24", 1200), ("Vitamin C 1000mg x30", 6800),
       ("Loratadine 10mg x10", 2400), ("Hand Sanitiser 500ml", 3500),
       ("Plasters x40", 2200), ("Oral Rehydration Salts x5", 1500)]
INKWELL = [("A4 Paper, ream", 7500), ("Ballpoint pens x12", 2400),
           ("Stapler", 4800), ("Box files x3", 6300),
           ("Whiteboard markers x4", 3200)]
THAMESIDE = [("Flat White", 3.60), ("English Breakfast", 14.50),
             ("Avocado Toast", 11.00), ("Fresh Orange Juice", 4.20),
             ("Pot of Tea", 3.20), ("Almond Croissant", 3.95)]
LARDER = [("Sourdough Loaf", 4.50), ("Cheddar 200g", 3.80),
          ("Semi-skimmed Milk 2L", 1.85), ("Bananas x5", 1.20),
          ("Greek Yoghurt 500g", 2.65), ("Still Water 6x1.5L", 3.10)]
BLUECART = [("Phone charger, 25W USB-C", 18500),
            ("Noise-cancelling earbuds", 64000),
            ("Laptop stand, aluminium", 32000), ("HDMI cable 2m", 6500),
            ("Desk lamp, LED", 21000), ("Backpack, 20L", 27500),
            ("Kettle, 1.7L", 24900)]


def pick(rng, menu, n, qty=(1, 2)):
    return [Item(d, rng.randint(*qty), p) for d, p in rng.sample(menu, n)]


def build() -> list[Receipt]:
    rng = random.Random(20261212)
    r: list[Receipt] = []

    def add(**kw):
        rid = f"r{len(r) + 1:02d}"
        r.append(Receipt(id=rid, **kw))
        return rid

    vat_ng = [("VAT 7.5%", 0.075)]

    # Groceries in Lekki: thermal printer, cash and card.
    for date, time, pay in [("2026-09-05", "11:42", "cash"),
                            ("2026-09-26", "17:08", "card"),
                            ("2026-10-03", "10:31", "card"),
                            ("2026-11-07", "12:15", "transfer")]:
        add(kind="thermal", source="photo", merchant="Kola Fresh Market",
            location="14 Admiralty Way, Lekki Phase 1, Lagos", date=date,
            time=time, currency="NGN", category="groceries",
            items=pick(rng, KOLA, rng.randint(4, 7)), payment=pay)

    # Coffee on Victoria Island, VAT added.
    brew_ids = []
    for date, time in [("2026-09-09", "08:47"), ("2026-10-02", "09:12"),
                       ("2026-11-04", "08:55"), ("2026-11-11", "16:20")]:
        brew_ids.append(add(
            kind="thermal", source="photo", merchant="Brew & Co. Coffee",
            location="22 Adeola Odeku St, Victoria Island, Lagos",
            date=date, time=time, currency="NGN", category="dining",
            items=pick(rng, BREW, rng.randint(2, 3)), payment="card",
            taxes=vat_ng))

    # A Lagos restaurant: VAT, consumption tax and a service charge.
    for date, time in [("2026-09-18", "13:40"), ("2026-11-20", "20:05")]:
        add(kind="thermal", source="photo", merchant="Mama Tee's Kitchen",
            location="3 Herbert Macaulay Way, Yaba, Lagos", date=date,
            time=time, currency="NGN", category="dining",
            items=pick(rng, MAMA_TEE, rng.randint(3, 5)), payment="card",
            taxes=vat_ng + [("Consumption Tax 5%", 0.05)],
            service=("Service Charge 10%", 0.10))

    # Fuel: litres x price per litre.
    for date, time, litres in [("2026-09-12", "07:58", 32.5),
                               ("2026-10-08", "18:22", 28.0),
                               ("2026-11-09", "08:10", 35.4)]:
        add(kind="fuel", source="photo", merchant="Ovia Fuel",
            location="Lekki-Epe Expressway, Ikota, Lagos", date=date,
            time=time, currency="NGN", category="fuel",
            items=[Item("PMS (petrol), litres", litres, 1050)],
            payment="card", extra={"pump": rng.randint(1, 8)})

    for date, time in [("2026-09-22", "19:30"), ("2026-11-02", "12:44")]:
        add(kind="thermal", source="photo", merchant="Ivy Lane Pharmacy",
            location="7 Awolowo Road, Ikoyi, Lagos", date=date, time=time,
            currency="NGN", category="health",
            items=pick(rng, IVY, rng.randint(2, 4)), payment="card")

    add(kind="thermal", source="photo", merchant="Inkwell Office Supplies",
        location="41 Allen Avenue, Ikeja, Lagos", date="2026-10-06",
        time="14:02", currency="NGN", category="office",
        items=pick(rng, INKWELL, 4), payment="transfer", taxes=vat_ng)

    # London trip, 12-17 October: UK VAT is included in prices.
    vat_uk = [("VAT 20%", 0.20)]
    for date, time, svc in [("2026-10-13", "09:05", None),
                            ("2026-10-16", "12:48",
                             ("Optional service 12.5%", 0.125))]:
        add(kind="thermal", source="photo", merchant="Thameside Café",
            location="58 Bankside, London SE1", date=date, time=time,
            currency="GBP", category="dining",
            items=pick(rng, THAMESIDE, rng.randint(2, 4)), payment="card",
            taxes=vat_uk, tax_included=True, service=svc)
    add(kind="thermal", source="photo", merchant="Larder & Loaf",
        location="112 Borough High St, London SE1", date="2026-10-14",
        time="19:21", currency="GBP", category="groceries",
        items=pick(rng, LARDER, 5), payment="card")

    # App screenshots.
    for date, time, frm, to, fare in [
        ("2026-09-03", "07:41", "Lekki Phase 1", "Victoria Island", 4850),
        ("2026-09-30", "22:16", "Ikeja GRA", "Lekki Phase 1", 11200),
        ("2026-10-21", "08:05", "Lekki Phase 1", "Murtala Muhammed Airport",
         14300),
        ("2026-11-14", "19:52", "Victoria Island", "Yaba", 6700),
    ]:
        add(kind="ride", source="screenshot", merchant="Zuma Ride",
            location="Lagos", date=date, time=time, currency="NGN",
            category="transport",
            items=[Item("Trip fare", 1, fare), Item("Booking fee", 1, 350)],
            payment="card", extra={"from": frm, "to": to})
    for date, time, amount in [("2026-09-15", "21:03", 20000),
                               ("2026-10-28", "07:30", 25000)]:
        add(kind="token", source="screenshot", merchant="Lumen Power",
            location="Lagos", date=date, time=time, currency="NGN",
            category="utilities",
            items=[Item("Prepaid electricity token", 1, amount)],
            payment="transfer", taxes=vat_ng, tax_included=True,
            extra={"meter": "0427 1180 3365",
                   "token": f"{rng.randint(10**19, 10**20 - 1)}"})
    add(kind="cinema", source="screenshot", merchant="Marina Screens",
        location="Marina, Lagos Island", date="2026-11-21", time="18:45",
        currency="NGN", category="entertainment",
        items=[Item("Standard ticket", 2, 5500),
               Item("Popcorn & drink combo", 1, 6000)], payment="card")
    for date, time, frm, to, fare in [
        ("2026-10-12", "15:20", "Heathrow T2", "Bankside, SE1", 68.40),
        ("2026-10-17", "05:55", "Bankside, SE1", "Heathrow T2", 72.10),
    ]:
        add(kind="cab_uk", source="screenshot", merchant="Capital Cabs",
            location="London", date=date, time=time, currency="GBP",
            category="transport", items=[Item("Fare", 1, fare)],
            payment="card", extra={"from": frm, "to": to})

    # A bank debit alert for a coffee already photographed: a duplicate.
    first = r[int(brew_ids[1][1:]) - 1]
    add(kind="bank_alert", source="screenshot", merchant="Brew & Co. Coffee",
        location="Victoria Island, Lagos", date=first.date,
        time=first.time, currency="NGN", category="dining",
        items=[Item("POS purchase", 1, first.total)], payment="card",
        duplicate_of=first.id,
        extra={"narration": "POS PURCHASE BREW AND CO VI LAGOS NG"})

    # Forwarded emails.
    bluecart_ids = []
    for date, time, n in [("2026-09-08", "14:20", 2),
                          ("2026-10-24", "21:47", 1),
                          ("2026-11-27", "10:03", 3)]:
        items = pick(rng, BLUECART, n, qty=(1, 1))
        items.append(Item("Delivery", 1, 2500))
        bluecart_ids.append(add(
            kind="bluecart", source="email", merchant="Bluecart",
            location="bluecart.example", date=date, time=time,
            currency="NGN", category="shopping", items=items,
            payment="card", extra={"order": f"BC-{rng.randint(10**6, 10**7)}",
                                   "forward_days": rng.randint(1, 12)}))
    for date in ["2026-09-01", "2026-10-01", "2026-11-01"]:
        add(kind="streamly", source="email", merchant="Streamly",
            location="streamly.example", date=date, time="00:12",
            currency="NGN", category="entertainment",
            items=[Item("Streamly Premium, monthly", 1, 7500)],
            payment="card", taxes=vat_ng, tax_included=True,
            extra={"auto_forward": True})
    for date, period in [("2026-09-04", "September 2026"),
                         ("2026-10-04", "October 2026"),
                         ("2026-11-04", "November 2026")]:
        add(kind="fibrelink", source="email", merchant="Fibrelink",
            location="fibrelink.example", date=date, time="06:00",
            currency="NGN", category="utilities",
            items=[Item(f"Home Fibre 100 Mbps, {period}", 1, 38000)],
            payment="card", taxes=vat_ng,
            extra={"auto_forward": True,
                   "invoice": f"FL-{rng.randint(10**5, 10**6)}"})
    # US date format: 09/12/2026 means 12 September here.
    for date, us in [("2026-09-12", "09/12/2026"),
                     ("2026-11-06", "11/06/2026")]:
        add(kind="northpeak", source="email", merchant="Northpeak Software",
            location="Portland, OR, USA", date=date, time="15:00",
            currency="USD", category="office",
            items=[Item("Northpeak Notes Pro, monthly", 1, 12.00)],
            payment="card", taxes=[("Sales tax", 0.0)],
            extra={"us_date": us, "auto_forward": True})
    add(kind="okra", source="email", merchant="Okra Books",
        location="Surulere, Lagos", date="2026-10-09", time="16:33",
        currency="NGN", category="shopping",
        items=[Item("Things Fall Apart (paperback)", 1, 8500),
               Item("Americanah (paperback)", 1, 12500)],
        payment="transfer", extra={"forward_days": 3})
    add(kind="skyward", source="email", merchant="Skyward Air",
        location="Lagos", date="2026-09-29", time="11:18", currency="NGN",
        category="travel",
        items=[Item("Fare LOS-LHR-LOS, economy", 1, 1185000),
               Item("Taxes, fees and charges", 1, 412600)],
        payment="card",
        extra={"pnr": "SKW7QX", "forward_days": 2})
    add(kind="hotel", source="email", merchant="Hollow Oak Hotel",
        location="9 Park Street, London SE1", date="2026-10-17",
        time="05:30", currency="GBP", category="travel",
        items=[Item("Classic double room, nights", 5, 142.00),
               Item("Breakfast", 5, 16.50)],
        payment="card", taxes=vat_uk, tax_included=True,
        extra={"invoice": "HO-26-10471", "forward_days": 5,
               "arrive": "12 October 2026", "depart": "17 October 2026"})
    # The same Bluecart order forwarded twice by mistake.
    again = r[int(bluecart_ids[1][1:]) - 1]
    add(kind="bluecart", source="email", merchant="Bluecart",
        location="bluecart.example", date=again.date, time=again.time,
        currency="NGN", category="shopping", items=again.items,
        payment="card", duplicate_of=again.id,
        extra={**again.extra, "forward_days": again.extra["forward_days"]
               + 4})
    # Not a receipt: a promotion forwarded by accident.
    add(kind="promo", source="email", merchant="Bluecart",
        location="bluecart.example", date="2026-11-25", time="09:00",
        currency="NGN", category="shopping", items=[], payment="card",
        is_receipt=False, extra={"forward_days": 1})
    return r
