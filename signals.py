"""Sygnaly dla portfela 'smart': trend z cen Hyperliquid + zakupy/sprzedaze insiderow (OpenInsider, dane SEC Form 4)."""
import re, time, json, urllib.request
from paper_hl import post, CTX

# rynki xyz:, ktore NIE sa spolkami z gieldy USA o tym samym tickerze (np. ANT = Anthropic, nie spolka "ANT")
NOT_US_STOCK = {"ANT", "OAI", "SPCX", "SP500", "GOLD", "SILVER", "ALUMINIUM", "COPPER", "OIL", "NATGAS"}

UA = {"User-Agent": "Mozilla/5.0 (paper-trading research script)"}


def trend(coin, hours=72):
    """+1 gdy cena nad srednia z ostatnich `hours` godzin, -1 gdy pod, 0 gdy brak danych."""
    end = int(time.time() * 1000)
    try:
        c = post({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1h",
                                                    "startTime": end - hours * 3600_000, "endTime": end}})
    except Exception:
        return 0
    closes = [float(x["c"]) for x in c or []]
    if len(closes) < hours // 2:
        return 0
    sma = sum(closes) / len(closes)
    return 1 if closes[-1] > sma else -1


def insiders():
    """ticker -> netto $ (zakupy P - sprzedaze S) insiderow z 30 dni, transakcje > $100k."""
    url = "http://openinsider.com/screener?fd=30&td=0&vl=100&xp=1&xs=1&sortcol=0&cnt=1000&page=1"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
            s = r.read().decode("utf-8", "ignore")
    except Exception as e:
        print("  insiderzy: blad pobierania", e)
        return {}
    net = {}
    for row in re.findall(r"<tr style=\"background:#[0-9a-f]+\">(.*?)</tr>", s, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) < 13:
            continue
        m = re.search(r'href="/([A-Z][A-Z.]*)"', cells[3])
        kind = re.sub(r"<[^>]+>", "", cells[7]).strip()[:1]
        val = re.sub(r"[^\d]", "", re.sub(r"<[^>]+>", "", cells[12]))
        if not m or not val or kind not in "PS":
            continue
        net[m.group(1)] = net.get(m.group(1), 0) + (int(val) if kind == "P" else -int(val))
    return net


def apply_smart(target, prices, insider_long=0.05, buy_min=1_000_000, sell_max=-5_000_000):
    """Filtruje pozycje traderow trendem i dokleja sygnaly insiderow dla akcji xyz:."""
    out = {}
    for c, v in target.items():
        tr = trend(c)
        if tr != 0 and (v > 0) == (tr > 0):
            out[c] = v
    net = insiders()
    added = []
    for t, n in net.items():
        coin = f"xyz:{t}"
        if coin not in prices or t in NOT_US_STOCK:
            continue
        if n >= buy_min and trend(coin) >= 0:
            out[coin] = out.get(coin, 0) + insider_long
            added.append(f"{t}(+${n/1e6:.1f}M)")
        elif n <= sell_max and out.get(coin, 0) > 0:
            out.pop(coin)
            added.append(f"{t}(insiderzy sprzedaja ${-n/1e6:.1f}M, usuwam long)")
    print(f"  trend: zostalo {len(out)}/{len(target)} pozycji; insiderzy: {', '.join(added) or 'brak sygnalow na rynkach xyz'}")
    return out
