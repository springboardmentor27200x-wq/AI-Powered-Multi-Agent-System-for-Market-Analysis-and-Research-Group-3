"""Generate docs/erd.svg from the Milestone 1 table definitions.

Run from the repository root:  python3 docs/generate_erd.py
"""

from pathlib import Path

W, H = 1300, 1160
PANEL = "#171a21"
HEAD = "#1d222c"
BORDER = "#2a3140"
INK = "#e6e8ee"
MUTED = "#9aa3b2"
TYPE = "#6f7887"
ACCENT = "#5b8def"
FK = "#d9a05b"
UK = "#57b894"
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"

DOMAIN = {
    "identity": "#5b8def",
    "market": "#4fb3a5",
    "research": "#a78bfa",
    "bookmark": "#8b93a3",
}

# name: (x, y, width, domain, live, [(column, type, marker)])
TABLES = {
    "users": (80, 150, 320, "identity", True, [
        ("id", "int", "PK"), ("email", "varchar(320)", "UK"),
        ("password_hash", "varchar(255)", ""), ("full_name", "varchar(120)", ""),
        ("market_pref", "enum", ""), ("default_period", "enum", ""),
        ("is_active", "bool", ""), ("created_at", "datetime", ""),
        ("updated_at", "datetime", ""),
    ]),
    "instruments": (80, 385, 320, "market", True, [
        ("id", "int", "PK"), ("symbol", "varchar(32)", ""),
        ("name", "varchar(200)", ""), ("exchange", "enum", ""),
        ("market", "enum", ""), ("currency", "varchar(3)", ""),
        ("timezone", "varchar(64)", ""), ("provider_symbol", "varchar(32)", "UK"),
        ("sector", "varchar(64)", ""), ("is_active", "bool", ""),
        ("created_at", "datetime", ""),
    ]),
    "saved_stocks": (80, 650, 320, "bookmark", False, [
        ("id", "int", "PK"), ("user_id", "int", "FK"),
        ("instrument_id", "int", "FK"), ("created_at", "datetime", ""),
    ]),
    "refresh_tokens": (460, 150, 350, "identity", True, [
        ("id", "int", "PK"), ("user_id", "int", "FK"),
        ("token_hash", "sha256", "UK"), ("expires_at", "datetime", ""),
        ("revoked_at", "datetime", ""), ("user_agent", "varchar(255)", ""),
        ("ip", "varchar(45)", ""), ("created_at", "datetime", ""),
    ]),
    "price_bars": (460, 370, 350, "market", True, [
        ("id", "int", "PK"), ("instrument_id", "int", "FK"),
        ("date", "date", ""), ("open", "float", ""), ("high", "float", ""),
        ("low", "float", ""), ("close", "float", ""), ("adj_close", "float", ""),
        ("volume", "bigint", ""), ("is_adjusted", "bool", ""),
        ("source", "varchar(32)", ""), ("retrieved_at", "datetime", ""),
    ]),
    "data_quality_reports": (460, 650, 350, "market", True, [
        ("id", "int", "PK"), ("instrument_id", "int", "FK"),
        ("period", "enum", ""), ("provider", "varchar(32)", ""),
        ("status", "enum", ""), ("rows_fetched / stored", "int", ""),
        ("rows_dropped / quarantined", "int", ""), ("duplicates_removed", "int", ""),
        ("window_start", "date", ""), ("window_end", "date", ""),
        ("findings", "json", ""), ("created_at", "datetime", ""),
    ]),
    "research_tasks": (460, 910, 350, "research", False, [
        ("id", "int", "PK"), ("user_id", "int", "FK"),
        ("instrument_id", "int", "FK"), ("ticker", "varchar(32)", ""),
        ("market", "enum", ""), ("requested_period", "enum", ""),
        ("status", "enum", ""), ("error_message", "text", ""),
        ("created_at", "datetime", ""), ("completed_at", "datetime", ""),
    ]),
    "agent_results": (880, 150, 340, "research", False, [
        ("id", "int", "PK"), ("task_id", "int", "FK"),
        ("agent_name", "varchar(32)", ""), ("status", "enum", ""),
        ("output_json", "json", ""), ("error_message", "text", ""),
        ("created_at", "datetime", ""),
    ]),
    "source_documents": (880, 350, 340, "research", False, [
        ("id", "int", "PK"), ("task_id", "int", "FK"),
        ("source_type", "enum", ""), ("title", "varchar(500)", ""),
        ("source_url", "varchar(1000)", ""), ("published_at", "datetime", ""),
        ("retrieved_at", "datetime", ""), ("content_hash", "sha256", ""),
    ]),
    "research_reports": (880, 565, 340, "research", False, [
        ("id", "int", "PK"), ("task_id", "int, unique", "FK"),
        ("report_content", "text", ""), ("summary", "text", ""),
        ("limitations", "text", ""), ("created_at", "datetime", ""),
    ]),
}

HEADER, ROW, PAD = 32, 15, 8

RELS = [
    ("refresh_tokens", "user_id", "users", "id"),
    ("saved_stocks", "user_id", "users", "id", 2),
    ("saved_stocks", "instrument_id", "instruments", "id", 1),
    ("price_bars", "instrument_id", "instruments", "id"),
    ("data_quality_reports", "instrument_id", "instruments", "id", 1),
    ("research_tasks", "user_id", "users", "id", 1),
    ("research_tasks", "instrument_id", "instruments", "id", 2),
    ("agent_results", "task_id", "research_tasks", "id", 1),
    ("source_documents", "task_id", "research_tasks", "id", 2),
    ("research_reports", "task_id", "research_tasks", "id", 3),
]


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def height(name: str) -> int:
    return HEADER + len(TABLES[name][5]) * ROW + PAD


def row_y(name: str, column: str) -> float:
    for index, (col, _, _) in enumerate(TABLES[name][5]):
        if col == column:
            return TABLES[name][1] + HEADER + PAD / 2 + index * ROW + ROW / 2
    raise KeyError(f"{name}.{column}")


def draw_table(name: str) -> str:
    x, y, w, domain, live, cols = TABLES[name]
    h = height(name)
    dash = "" if live else ' stroke-dasharray="4 4"'
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{PANEL}" stroke="{BORDER}"{dash}/>',
        f'<path d="M {x} {y + 10} q 0 -10 10 -10 h 4 v {h} h -4 q -10 0 -10 -10 z" fill="{DOMAIN[domain]}" opacity="0.85"/>',
        f'<text x="{x + 20}" y="{y + 21}" fill="{INK}" font-size="13" font-weight="650" '
        f'font-family="{FONT}">{name}</text>',
    ]
    if live:
        out.append(f'<circle cx="{x + w - 16}" cy="{y + 16}" r="3" fill="{UK}"/>')
    else:
        out.append(f'<text x="{x + w - 12}" y="{y + 20}" fill="{MUTED}" font-size="9" '
                   f'text-anchor="end" font-family="{FONT}">M2-M4</text>')
    out.append(f'<line x1="{x}" y1="{y + HEADER}" x2="{x + w}" y2="{y + HEADER}" stroke="{BORDER}"/>')

    for index, (column, ctype, marker) in enumerate(cols):
        ry = y + HEADER + PAD / 2 + index * ROW
        baseline = ry + ROW / 2 + 3.6
        if index % 2 == 0:
            out.append(f'<rect x="{x + 4}" y="{ry}" width="{w - 8}" height="{ROW}" fill="#1b1f28"/>')
        colour = {"PK": ACCENT, "FK": FK, "UK": UK}.get(marker, MUTED)
        weight = "600" if marker else "400"
        out.append(f'<text x="{x + 32}" y="{baseline}" fill="{colour}" font-size="10" '
                   f'font-weight="{weight}" font-family="{FONT}">{esc(column)}</text>')
        out.append(f'<text x="{x + w - 10}" y="{baseline}" fill="{TYPE}" font-size="8.5" '
                   f'text-anchor="end" font-family="{FONT}">{esc(ctype)}</text>')
        if marker:
            out.append(f'<text x="{x + 12}" y="{baseline}" fill="{colour}" font-size="8" '
                       f'font-weight="700" font-family="{FONT}">{marker}</text>')
    return "\n".join(out)


def draw_rel(child: str, fk: str, parent: str, pk: str, lane: int = 1) -> str:
    cx = TABLES[child][0]
    px, _, pw = TABLES[parent][0], TABLES[parent][1], TABLES[parent][2]
    cy, py = row_y(child, fk), row_y(parent, pk)

    if cx == px:  # same column: run down a lane to the left of the boxes
        lane_x = px - 18 - 14 * lane
        return (
            f'<path d="M {cx} {cy} H {lane_x} V {py} H {px}" fill="none" stroke="{ACCENT}" '
            f'stroke-opacity="0.45" stroke-width="1.1" marker-end="url(#arrow)"/>'
        )

    if cx > px:  # child to the right: enter the parent's right edge
        x1, x2 = cx, px + pw
        mid = (x1 + x2) / 2 + 6 * (lane - 1)
    else:
        x1, x2 = cx + TABLES[child][2], px
        mid = (x1 + x2) / 2 - 6 * (lane - 1)
    return (
        f'<path d="M {x1} {cy} C {mid} {cy}, {mid} {py}, {x2} {py}" fill="none" '
        f'stroke="{ACCENT}" stroke-opacity="0.5" stroke-width="1.1" marker-end="url(#arrow)"/>'
    )


def main() -> None:
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" '
        'markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 0 L 10 5 L 0 10 z" fill="#5b8def"/></marker></defs>',
        f'<rect width="{W}" height="{H}" fill="#0f1115"/>',
        f'<text x="32" y="46" fill="{INK}" font-size="20" font-weight="700" '
        f'font-family="{FONT}">Milestone 1 — database schema</text>',
        f'<text x="32" y="71" fill="{MUTED}" font-size="11.5" font-family="{FONT}">'
        '10 tables · SQLAlchemy 2.x + Alembic · SQLite locally, PostgreSQL by configuration'
        '</text>',
    ]

    for rel in RELS:
        svg.append(draw_rel(*rel))
    for name in TABLES:
        svg.append(draw_table(name))

    # Legend, bottom right
    lx, ly, lw, lh = 880, 760, 340, 196
    svg.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="8" fill="{PANEL}" '
               f'stroke="{BORDER}"/>')
    svg.append(f'<text x="{lx + 18}" y="{ly + 24}" fill="{INK}" font-size="11.5" '
               f'font-weight="650" font-family="{FONT}">Legend</text>')

    legend_rows = [
        (ACCENT, "PK", "primary key", "700"),
        (FK, "FK", "foreign key", "700"),
        (UK, "UK", "unique constraint", "700"),
        (UK, "●", "live in Milestone 1", "400"),
        (MUTED, "- -", "table exists, populated in M2-M4", "400"),
    ]
    for index, (colour, glyph, text, weight) in enumerate(legend_rows):
        ry = ly + 48 + index * 19
        svg.append(f'<text x="{lx + 18}" y="{ry}" fill="{colour}" font-size="9" '
                   f'font-weight="{weight}" font-family="{FONT}">{glyph}</text>')
        svg.append(f'<text x="{lx + 46}" y="{ry}" fill="{MUTED}" font-size="10" '
                   f'font-family="{FONT}">{text}</text>')

    svg.append(f'<text x="{lx + 18}" y="{ly + 158}" fill="{MUTED}" font-size="10" '
               f'font-family="{FONT}">Domains</text>')
    for index, (key, label) in enumerate(
        [("identity", "identity"), ("market", "market data"),
         ("research", "research"), ("bookmark", "bookmarks")]
    ):
        dx = lx + 18 + index * 80
        svg.append(f'<rect x="{dx}" y="{ly + 168}" width="8" height="8" rx="2" fill="{DOMAIN[key]}"/>')
        svg.append(f'<text x="{dx + 13}" y="{ly + 176}" fill="{MUTED}" font-size="9" '
                   f'font-family="{FONT}">{label}</text>')

    svg.append(f'<text x="32" y="{H - 18}" fill="#5c6573" font-size="9.5" '
               f'font-family="{FONT}">Generated from backend/app/models.py · full DDL and '
               'rationale in docs/schema.md</text>')
    svg.append("</svg>")

    path = Path("docs/erd.svg")
    path.write_text("\n".join(svg))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
