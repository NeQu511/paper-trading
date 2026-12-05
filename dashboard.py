"""Generuje dashboard.html z plikow <tag>_equity.csv / <tag>_state.json / <tag>_trades.csv."""
import csv, json, os, html, time

PORTFELE = [
    ("paper", "Agresywny", "dźwignia 3x, bez zabezpieczeń", "#e5484d"),
    ("ostrozny", "Ostrożny", "1x, stop-loss 15%, min. 3 zgodnych", "#3b82f6"),
    ("sredni", "Średni", "2x, stop-loss 10%, min. 2 zgodnych", "#f59e0b"),
    ("zgoda5", "Zgoda 5", "1x, min. 5 z 10 zgodnych", "#10b981"),
    ("malo", "Mało", "0,5x, stop-loss 10%", "#a855f7"),
    ("smart", "Smart", "1x, stop 15%, trend 72h + insiderzy (SEC)", "#06b6d4"),
]
START = 1000.0


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def max_dd(vals):
    peak, dd = START, 0.0
    for v in vals:
        peak = max(peak, v)
        dd = max(dd, (peak - v) / peak)
    return dd


def main():
    series, rows = {}, []
    for tag, name, desc, color in PORTFELE:
        eq = read_csv(f"{tag}_equity.csv")
        pts = [(r["czas"], float(r["saldo_usd"])) for r in eq]
        series[tag] = pts
        st_file = "paper_state.json" if tag == "paper" else f"{tag}_state.json"
        pos = json.load(open(st_file)).get("pos", {}) if os.path.exists(st_file) else {}
        trades = read_csv(f"{tag}_trades.csv")
        last = pts[-1][1] if pts else START
        rows.append(dict(tag=tag, name=name, desc=desc, color=color, last=last,
                         pct=(last / START - 1) * 100, dd=max_dd([v for _, v in pts]) * 100,
                         n=len(trades), pos=pos, rounds=len(pts)))
    rows.sort(key=lambda r: -r["last"])

    # wykres SVG
    W, H, P = 900, 320, 50
    times = sorted({t for pts in series.values() for t, _ in pts})
    allv = [v for pts in series.values() for _, v in pts] + [START]
    lo, hi = min(allv), max(allv)
    pad = max((hi - lo) * 0.1, 5)
    lo, hi = lo - pad, hi + pad
    X = lambda t: P + (times.index(t) / max(len(times) - 1, 1)) * (W - 2 * P)
    Y = lambda v: H - P + 10 - (v - lo) / (hi - lo) * (H - 2 * P)
    svg = [f'<svg viewBox="0 0 {W} {H+10}" class="chart">']
    for i in range(5):
        v = lo + (hi - lo) * i / 4
        svg.append(f'<line x1="{P}" x2="{W-P}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/>'
                   f'<text x="{P-8}" y="{Y(v)+4:.1f}" class="ax" text-anchor="end">{v:,.0f}</text>')
    svg.append(f'<line x1="{P}" x2="{W-P}" y1="{Y(START):.1f}" y2="{Y(START):.1f}" class="base"/>')
    if times:
        for t in (times[0], times[-1]):
            svg.append(f'<text x="{X(t):.1f}" y="{H+5}" class="ax" text-anchor="middle">{t[5:]}</text>')
    for tag, name, desc, color in PORTFELE:
        pts = series[tag]
        if not pts:
            continue
        d = " ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in pts)
        svg.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        t, v = pts[-1]
        svg.append(f'<circle cx="{X(t):.1f}" cy="{Y(v):.1f}" r="4" fill="{color}"><title>{name}: ${v:,.2f}</title></circle>')
    svg.append("</svg>")

    cards = []
    for i, r in enumerate(rows):
        top = sorted(r["pos"].items(), key=lambda kv: -abs(kv[1]))[:0]
        cls = "up" if r["pct"] >= 0 else "down"
        cards.append(f"""
<tr><td>{i+1}</td><td><span class="dot" style="background:{r['color']}"></span><b>{r['name']}</b><div class="sub">{html.escape(r['desc'])}</div></td>
<td class="num">${r['last']:,.2f}</td><td class="num {cls}">{r['pct']:+.2f}%</td>
<td class="num">−{r['dd']:.1f}%</td><td class="num">{len(r['pos'])}</td><td class="num">{r['n']}</td><td class="num">{r['rounds']}</td></tr>""")

    legend = "".join(f'<span><i style="background:{c}"></i>{n}</span>' for _, n, _, c in PORTFELE)
    page = f"""<!doctype html><html lang="pl"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="300"><title>Paper trading — dashboard</title>
<style>
body{{font-family:system-ui,Segoe UI,sans-serif;background:#0f1115;color:#e6e8eb;margin:0;padding:28px;max-width:1000px;margin:auto}}
h1{{font-size:22px;margin:0 0 4px}} .muted{{color:#8b919a;font-size:13px}}
.box{{background:#171a21;border:1px solid #262a33;border-radius:12px;padding:18px;margin-top:18px}}
.chart{{width:100%}} .grid{{stroke:#262a33}} .base{{stroke:#8b919a;stroke-dasharray:4 4}}
.ax{{fill:#8b919a;font-size:11px}} .legend span{{margin-right:16px;font-size:13px}}
.legend i,.dot{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}}
table{{width:100%;border-collapse:collapse;font-size:14px}} th{{text-align:left;color:#8b919a;font-weight:500;padding:8px}}
td{{padding:10px 8px;border-top:1px solid #262a33;vertical-align:top}} .num{{text-align:right;font-variant-numeric:tabular-nums}}
th.num{{text-align:right}} .sub{{color:#8b919a;font-size:12px;margin-top:2px}} .up{{color:#10b981}} .down{{color:#e5484d}}
.warn{{color:#f59e0b;font-size:13px}}
</style></head><body>
<h1>Paper trading — kopiowanie topowych traderów Hyperliquid</h1>
<div class="muted">Wirtualne pieniądze, start po $1000 na portfel. Aktualizacja: {time.strftime('%Y-%m-%d %H:%M')} · strona odświeża się co 5 min, dane co godzinę.</div>
<div class="box"><div class="legend">{legend}</div>{''.join(svg)}</div>
<div class="box"><table><tr><th>#</th><th>Portfel</th><th class="num">Saldo</th><th class="num">Wynik</th><th class="num">Max spadek</th><th class="num">Pozycje</th><th class="num">Transakcje</th><th class="num">Rundy</th></tr>{''.join(cards)}</table></div>
<p class="warn">Symulacja bez fundingu, ceny mid. To nie są prawdziwe transakcje ani prognoza przyszłych wyników.</p>
</body></html>"""
    with open("dashboard.html", "w", encoding="utf-8") as f:
        f.write(page)
    print("dashboard.html zaktualizowany")


if __name__ == "__main__":
    main()
