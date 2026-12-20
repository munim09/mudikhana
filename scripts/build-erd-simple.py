"""Hand-laid-out, tables-only ERD for Mudikhana. Usage: python scripts/build-erd-simple.py docs/erd-simple.svg
Layout is manual: when tables/relationships change in draft.md, update N (boxes) and E (edges) here."""
import sys

OUT = sys.argv[1]
BW, BH = 200, 48

GROUPS = {
    "acct":  ("People & accounts", "#DBEAFE", "#2563EB"),
    "shop":  ("Shop & catalog",    "#DCFCE7", "#16A34A"),
    "cart":  ("Shopping",          "#FEF3C7", "#D97706"),
    "order": ("Orders",            "#FFE4E6", "#E11D48"),
    "chat":  ("Chat",              "#EDE9FE", "#7C3AED"),
    "admin": ("Alerts & admin",    "#F1F5F9", "#64748B"),
}

X0, X1, X2, X3, X4, X5, X6 = 100, 390, 700, 990, 1260, 1530, 1790
L = lambda x: x - BW // 2
R = lambda x: x + BW // 2

# name: (cx, cy, group, w, h)
N = {
    "USER_ROLES":    (X0, 150, "acct"),
    "ADDRESSES":     (X0, 250, "acct"),
    "NOTIFICATIONS": (X0, 520, "admin"),
    "REPORTS":       (X0, 620, "admin"),
    "AUDIT_LOGS":    (X0, 720, "admin"),
    "USERS":         (X1, 525, "acct", BW, 870),
    "WISHLIST_ITEMS": (X4, 120, "cart"),
    "CARTS":         (X2, 200, "cart"),
    "CART_ITEMS":    (X3, 300, "cart"),
    "ORDER_STATUS_HISTORY": (X2, 400, "order"),
    "ORDERS":        (X2, 520, "order", BW, 64),
    "ORDER_ITEMS":   (X3, 420, "order"),
    "ORDER_REVISIONS": (X3, 620, "order"),
    "DELIVERIES":    (X3, 700, "order"),
    "ORDER_REVISION_ITEMS": (X4, 620, "order"),
    "CONVERSATIONS": (X2, 820, "chat"),
    "MESSAGES":      (X2, 930, "chat"),
    "ITEMS":         (X4, 300, "shop"),
    "CATEGORIES":    (X4, 420, "shop"),
    "UNITS":         (X5, 420, "shop"),
    "SHOPS":         (X6, 455, "shop", BW, 790),
}
SUB = {
    "USERS": "consumers · owners · admins",
    "SHOPS": "run by owners",
    "ORDERS": "negotiated order",
}

U, S = "#2563EB", "#16A34A"
G = "#64748B"
# (parent, child, points, label, parent_card, child_card, optional, color, label_pos)
E = [
    ("USERS", "USER_ROLES", [(L(X1), 150), (R(X0), 150)], "has", "1", "N", False, U, None),
    ("USERS", "ADDRESSES", [(L(X1), 250), (R(X0), 250)], "has", "1", "N", False, U, None),
    ("USERS", "NOTIFICATIONS", [(L(X1), 520), (R(X0), 520)], "receives", "1", "N", False, U, None),
    ("USERS", "REPORTS", [(L(X1), 620), (R(X0), 620)], "files", "1", "N", False, U, None),
    ("USERS", "AUDIT_LOGS", [(L(X1), 720), (R(X0), 720)], "performs", "1", "N", True, U, None),
    ("USERS", "SHOPS", [(X1, 90), (X1, 46), (X6, 46), (X6, 60)], "owns", "1", "N", False, U, ((X1 + X6) / 2, 46)),
    ("USERS", "WISHLIST_ITEMS", [(R(X1), 120), (L(X4), 120)], "saves", "1", "N", False, U, (X2, 120)),
    ("SHOPS", "WISHLIST_ITEMS", [(L(X6), 120), (R(X4), 120)], "saved as", "1", "N", True, S, None),
    ("ITEMS", "WISHLIST_ITEMS", [(X4, 276), (X4, 144)], "saved as", "1", "N", True, S, (X4, 236)),
    ("USERS", "CARTS", [(R(X1), 200), (L(X2), 200)], "has", "1", "N", False, U, None),
    ("SHOPS", "CARTS", [(L(X6), 190), (R(X2), 190)], "receives", "1", "N", False, S, (X5, 190)),
    ("CARTS", "CART_ITEMS", [(X2 + 50, 224), (X2 + 50, 300), (L(X3), 300)], "contains", "1", "N", False, G, (X2 + 110, 300)),
    ("ITEMS", "CART_ITEMS", [(L(X4), 292), (R(X3), 292)], "", "1", "N", True, S, None),
    ("SHOPS", "ITEMS", [(L(X6), 296), (R(X4), 296)], "sells", "1", "N", False, S, None),
    ("CATEGORIES", "ITEMS", [(X4 - 40, 396), (X4 - 40, 324)], "groups", "1", "N", False, S, (X4 - 40, 362)),
    ("UNITS", "ITEMS", [(X5, 396), (X5, 355), (X4 + 80, 355), (X4 + 80, 324)], "measures", "1", "N", False, S, ((X4 + X5) / 2 + 40, 355)),
    ("CATEGORIES", "CATEGORIES", [(X4 - 60, 444), (X4 - 60, 474), (X4 + 60, 474), (X4 + 60, 444)], "parent of", "", "", True, S, (X4, 474)),
    ("USERS", "ORDER_STATUS_HISTORY", [(R(X1), 400), (L(X2), 400)], "changes", "1", "N", True, U, None),
    ("USERS", "ORDERS", [(R(X1), 520), (L(X2), 520)], "places", "1", "N", False, U, None),
    ("SHOPS", "ORDERS", [(L(X6), 535), (R(X2), 535)], "receives", "1", "N", False, S, (X5, 535)),
    ("ORDERS", "ORDER_STATUS_HISTORY", [(X2, 488), (X2, 424)], "logs", "1", "N", False, G, None),
    ("ORDERS", "ORDER_ITEMS", [(R(X2), 505), (R(X2) + 45, 505), (R(X2) + 45, 420), (L(X3), 420)], "contains", "1", "N", False, G, None),
    ("ITEMS", "ORDER_ITEMS", [(L(X4), 312), (L(X4) - 35, 312), (L(X4) - 35, 420), (R(X3), 420)], "", "1", "N", True, S, None),
    ("ORDER_ITEMS", "ORDER_ITEMS", [(X3 - 40, 444), (X3 - 40, 472), (X3 + 40, 472), (X3 + 40, 444)], "substituted by", "", "", True, G, (X3, 472)),
    ("ORDERS", "ORDER_REVISIONS", [(X2 + 70, 552), (X2 + 70, 620), (L(X3), 620)], "snapshots", "1", "N", False, G, (X2 + 118, 620)),
    ("ORDER_REVISIONS", "ORDER_REVISION_ITEMS", [(R(X3), 632), (L(X4), 632)], "", "1", "N", False, G, None),
    ("ORDER_ITEMS", "ORDER_REVISION_ITEMS", [(R(X3), 436), (L(X4) - 20, 436), (L(X4) - 20, 606), (L(X4), 606)], "copied to", "1", "N", True, G, (L(X4) - 20, 580)),
    ("ITEMS", "ORDER_REVISION_ITEMS", [(R(X4), 316), (R(X4) + 40, 316), (R(X4) + 40, 620), (R(X4), 620)], "", "1", "N", True, S, None),
    ("ORDER_REVISION_ITEMS", "ORDER_REVISION_ITEMS", [(X4 - 40, 644), (X4 - 40, 672), (X4 + 40, 672), (X4 + 40, 644)], "substituted by", "", "", True, G, (X4, 672)),
    ("ORDERS", "DELIVERIES", [(X2 + 70, 552), (X2 + 70, 700), (L(X3), 700)], "fulfilled by", "1", "0..1", False, G, (X2 + 118, 700)),
    ("ORDERS", "CONVERSATIONS", [(X2, 552), (X2, 796)], "about", "1", "N", True, G, (X2, 700)),
    ("USERS", "CONVERSATIONS", [(R(X1), 820), (L(X2), 820)], "starts", "1", "N", False, U, None),
    ("SHOPS", "CONVERSATIONS", [(L(X6), 820), (R(X2), 820)], "has", "1", "N", False, S, (X5, 820)),
    ("CONVERSATIONS", "MESSAGES", [(X2, 844), (X2, 906)], "contains", "1", "N", False, G, None),
    ("USERS", "MESSAGES", [(R(X1), 930), (L(X2), 930)], "sends", "1", "N", False, U, None),
]

W, H = 1990, 1110
out = []
a = out.append


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")


a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
  f'font-family="Segoe UI, Helvetica, Arial, sans-serif">')
a('<title>Mudikhana ERD (tables only)</title>')
a(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')
a('<text x="30" y="34" font-size="20" font-weight="700" fill="#0F172A">Mudikhana — tables &amp; relationships</text>')

a('<g transform="translate(30,24)">')
# ---- hop detection: horizontal segments jump over vertical segments of other edges
segs = []
for i, e in enumerate(E):
    p = e[2]
    for (x1, y1), (x2, y2) in zip(p, p[1:]):
        segs.append((i, x1, y1, x2, y2))


def hops_for(i, x1, y, x2):
    lo, hi = sorted((x1, x2))
    hs = []
    for j, vx1, vy1, vx2, vy2 in segs:
        if j == i or vx1 != vx2:
            continue
        vlo, vhi = sorted((vy1, vy2))
        if lo + 4 < vx1 < hi - 4 and vlo + 2 < y < vhi - 2:
            hs.append(vx1)
    return sorted(hs, reverse=x2 < x1)


def path_d(i, pts):
    d = [f"M{pts[0][0]},{pts[0][1]}"]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if y1 == y2:
            sgn = 1 if x2 > x1 else -1
            for hx in hops_for(i, x1, y1, x2):
                d.append(f"L{hx - 7 * sgn},{y1}")
                d.append(f"A7,7 0 0 {1 if sgn > 0 else 0} {hx + 7 * sgn},{y1}")
        d.append(f"L{x2},{y2}")
    return " ".join(d)


def card(pt, nxt, text, color):
    if not text:
        return
    (x, y), (nx, ny) = pt, nxt
    dx = (nx > x) - (nx < x)
    dy = (ny > y) - (ny < y)
    tx, ty = x + dx * 13, y + dy * 15
    if dx:   # horizontal: put text above line
        ty = y - 6
    else:    # vertical: put text to the right
        tx = x + 11
        ty += 4
    anchor = "middle" if dx else "start"
    a(f'<text x="{tx}" y="{ty}" font-size="12" font-weight="700" fill="{color}" text-anchor="{anchor}">{text}</text>')


# ---- edges
for i, (p, c, pts, label, pc, cc, opt, color, lpos) in enumerate(E):
    dash = ' stroke-dasharray="6 4"' if opt else ""
    a(f'<path d="{path_d(i, pts)}" fill="none" stroke="{color}" stroke-width="1.8"{dash} stroke-linejoin="round"/>')
    a(f'<circle cx="{pts[-1][0]}" cy="{pts[-1][1]}" r="3.2" fill="{color}"/>')

# ---- boxes
for name, v in N.items():
    cx, cy, g = v[:3]
    w = v[3] if len(v) > 3 else BW
    h = v[4] if len(v) > 4 else BH
    _, fill, stroke = GROUPS[g]
    hub = len(v) > 3
    a(f'<rect x="{cx - w / 2}" y="{cy - h / 2}" width="{w}" height="{h}" rx="10" fill="{fill}" '
      f'stroke="{stroke}" stroke-width="{2.6 if hub else 1.6}"/>')
    fs = 17 if hub else 13.5
    label = name.lower()
    if name in SUB:
        a(f'<text x="{cx}" y="{cy - 2}" font-size="{fs}" font-weight="700" fill="#0F172A" text-anchor="middle">{label}</text>')
        a(f'<text x="{cx}" y="{cy + 15}" font-size="11.5" fill="#475569" text-anchor="middle">{esc(SUB[name])}</text>')
    else:
        a(f'<text x="{cx}" y="{cy + 5}" font-size="{fs}" font-weight="600" fill="#0F172A" text-anchor="middle">{label}</text>')

# ---- edge labels and cardinalities (on top of boxes/lines)
for i, (p, c, pts, label, pc, cc, opt, color, lpos) in enumerate(E):
    card(pts[0], pts[1], pc, color)
    card(pts[-1], pts[-2], cc, color)
    if not label:
        continue
    if lpos is None:
        best = max(zip(pts, pts[1:]), key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
        lpos = ((best[0][0] + best[1][0]) / 2, (best[0][1] + best[1][1]) / 2)
    lx, ly = lpos
    tw = 6.3 * len(label) + 8
    a(f'<rect x="{lx - tw / 2}" y="{ly - 9}" width="{tw}" height="17" rx="4" fill="#FFFFFF" fill-opacity="0.92"/>')
    a(f'<text x="{lx}" y="{ly + 4}" font-size="11.5" font-style="italic" fill="#334155" text-anchor="middle">{esc(label)}</text>')

a('</g>')
# ---- legend
ly = 1030
a(f'<line x1="30" y1="{ly - 25}" x2="{W - 30}" y2="{ly - 25}" stroke="#E2E8F0"/>')
x = 30
for key, (title, fill, stroke) in GROUPS.items():
    a(f'<rect x="{x}" y="{ly}" width="22" height="16" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
    a(f'<text x="{x + 30}" y="{ly + 13}" font-size="13" fill="#0F172A">{esc(title)}</text>')
    x += 50 + 8 * len(title)

y2 = ly + 45
items = [
    ('<line x1="{x}" y1="{y}" x2="{x2}" y2="{y}" stroke="#64748B" stroke-width="1.8"/>', "required link"),
    ('<line x1="{x}" y1="{y}" x2="{x2}" y2="{y}" stroke="#64748B" stroke-width="1.8" stroke-dasharray="6 4"/>', "optional link (may be empty)"),
    ('<line x1="{x}" y1="{y}" x2="{x2}" y2="{y}" stroke="#2563EB" stroke-width="1.8"/>', "line from users"),
    ('<line x1="{x}" y1="{y}" x2="{x2}" y2="{y}" stroke="#16A34A" stroke-width="1.8"/>', "line from shops / items"),
]
x = 30
for tpl, txt in items:
    a(tpl.format(x=x, x2=x + 40, y=y2 - 4))
    a(f'<text x="{x + 48}" y="{y2}" font-size="13" fill="#334155">{txt}</text>')
    x += 70 + 7.4 * len(txt)
a(f'<text x="{x}" y="{y2}" font-size="13" fill="#334155"><tspan font-weight="700">1</tspan> / '
  f'<tspan font-weight="700">N</tspan> = one / many   ·   dot marks the "many" side   ·   '
  f'full columns: see erd.svg</text>')

a("</svg>")
open(OUT, "w", encoding="utf-8").write("\n".join(out))
print("wrote", OUT)
