"""
PAPER TRADING (wirtualne pieniadze) — kopiowanie topowych traderow Hyperliquid
(na Hyperliquid dziala Liquid; rynki "xyz:" to akcje typu ANT, AAPL).

Kazde uruchomienie:
 1. wybiera traderow z publicznego rankingu (kryteria nizej),
 2. czyta ich obecne pozycje,
 3. ustawia wirtualny portfel tak, zeby mial te same pozycje w tej samej
    proporcji do kapitalu (srednia z traderow), z limitem dzwigni,
 4. zapisuje transakcje (<tag>_trades.csv) i saldo (<tag>_equity.csv).

Zadnych prawdziwych zlecen. Uzycie:
  python paper_hl.py                                   # portfel "paper", dzwignia 3x
  python paper_hl.py --tag ostrozny --lev 1 --stop 0.15 --min-agree 3
  dodaj --reset, zeby zaczac portfel od nowa
"""
import json, os, sys, time, csv, ssl, urllib.request, argparse
try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = None

API = "https://api.hyperliquid.xyz/info"
STATE = "paper_state.json"
START_USD = 1000.0
MAX_LEVERAGE = 3.0       # domyslny limit lacznej ekspozycji
TOP_N = 10
FEE = 0.00045            # taker fee
SLIP = 0.0005            # poslizg
MIN_ORDER = 5.0          # USD — mniejszych zmian nie robimy
DEXES = ["", "xyz"]      # glowne perpy + akcje (xyz:)


def post(body):
    req = urllib.request.Request(API, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
                return json.load(r)
        except Exception:
            if i == 3:
                raise
            time.sleep(2 * (i + 1))


def pick_traders():
    req = urllib.request.Request("https://stats-data.hyperliquid.xyz/Mainnet/leaderboard")
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        rows = json.loads(r.read().decode("utf-8"))["leaderboardRows"]
    good = []
    for r in rows:
        w = {k: v for k, v in r["windowPerformances"]}
        av = float(r["accountValue"])
        m, wk, at = w["month"], w["week"], w["allTime"]
        if av < 100_000:
            continue
        if float(m["roi"]) < 0.10 or float(wk["roi"]) <= 0 or float(at["pnl"]) <= 0:
            continue
        if float(m["vlm"]) / av > 200:   # odrzuc market makerow / HFT
            continue
        good.append((float(m["pnl"]), r["ethAddress"], r.get("displayName"), av, float(m["roi"])))
    good.sort(reverse=True)
    return good[:TOP_N]


def mids():
    p = {}
    for d in DEXES:
        p.update({k: float(v) for k, v in post({"type": "allMids", "dex": d} if d else {"type": "allMids"}).items()
                  if not k.startswith("#") and not k.startswith("@")})
    return p


def exposures(addr):
    """coin -> ulamek kapitalu (ze znakiem: + long, - short)."""
    out, equity = {}, 0.0
    for d in DEXES:
        st = post({"type": "clearinghouseState", "user": addr, "dex": d} if d else
                  {"type": "clearinghouseState", "user": addr})
        equity += float(st["marginSummary"]["accountValue"])
        for ap in st.get("assetPositions", []):
            p = ap["position"]
            out[p["coin"]] = out.get(p["coin"], 0.0) + float(p["positionValue"]) * (1 if float(p["szi"]) > 0 else -1)
    if equity <= 0:
        return {}
    return {c: v / equity for c, v in out.items()}


def equity(s, px):
    return s["cash"] + sum(sz * px[c] for c, sz in s["pos"].items() if c in px)


def log(file, row, header):
    new = not os.path.exists(file)
    with open(file, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(header)
        w.writerow(row)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--tag", default="paper", help="nazwa portfela (pliki <tag>_state.json itd.)")
    ap.add_argument("--lev", type=float, default=MAX_LEVERAGE, help="maks. laczna dzwignia")
    ap.add_argument("--stop", type=float, default=0.0, help="stop-loss od szczytu, np. 0.15 = 15%%")
    ap.add_argument("--min-agree", type=int, default=0, help="min. liczba traderow w tym samym kierunku")
    ap.add_argument("--smart", action="store_true", help="filtr trendu + sygnaly insiderow (signals.py)")
    a = ap.parse_args()
    state_file = STATE if a.tag == "paper" else f"{a.tag}_state.json"
    if a.reset and os.path.exists(state_file):
        os.remove(state_file)
    s = json.load(open(state_file)) if os.path.exists(state_file) else {"cash": START_USD, "pos": {}, "start": time.time()}
    px = mids()
    now = time.strftime("%Y-%m-%d %H:%M")
    eq = equity(s, px)
    s["peak"] = max(s.get("peak", START_USD), eq)
    halted = time.time() < s.get("halt_until", 0)
    if a.stop and not halted and eq < s["peak"] * (1 - a.stop):
        print(f"STOP-LOSS: saldo ${eq:,.2f} spadlo >{a.stop*100:.0f}% od szczytu ${s['peak']:,.2f} — zamykam wszystko na 24h")
        s["halt_until"] = time.time() + 86400
        halted = True
    target, agree = {}, {}
    if not halted:
        traders = pick_traders()
        print(f"Wybrani traderzy ({len(traders)}):")
        for pnl, addr, name, av, roi in traders:
            try:
                ex = exposures(addr)
            except Exception as e:
                print(f"  {addr[:10]} blad: {e}"); continue
            print(f"  {(name or addr[:10]):<16} kapital ${av:>13,.0f}  miesiac +${pnl:>11,.0f} ({roi*100:5.1f}%)  pozycji {len(ex)}")
            for c, f in ex.items():
                target[c] = target.get(c, 0.0) + f / len(traders)
                agree.setdefault(c, []).append(1 if f > 0 else -1)
        if a.min_agree:
            target = {c: v for c, v in target.items()
                      if v and sum(1 for d in agree[c] if d == (1 if v > 0 else -1)) >= a.min_agree}
        if a.smart:
            from signals import apply_smart
            target = apply_smart(target, px)
    else:
        print("Portfel wstrzymany po stop-lossie do", time.strftime("%Y-%m-%d %H:%M", time.localtime(s["halt_until"])))
    gross = sum(abs(v) for v in target.values())
    scale = min(1.0, a.lev / gross) if gross else 1.0
    for c in sorted(set(target) | set(s["pos"])):
        if c not in px:
            continue
        want = target.get(c, 0.0) * scale * eq / px[c]
        have = s["pos"].get(c, 0.0)
        delta = want - have
        if delta == 0 or (abs(delta * px[c]) < MIN_ORDER and want != 0):
            continue
        side = 1 if delta > 0 else -1
        fill = px[c] * (1 + side * SLIP)
        cost = abs(delta * fill) * FEE
        s["cash"] -= delta * fill + cost
        s["pos"][c] = want
        if want == 0:
            s["pos"].pop(c, None)
        log(f"{a.tag}_trades.csv", [now, c, "KUP" if side > 0 else "SPRZEDAJ", round(delta, 6), fill, round(cost, 4)],
            ["czas", "rynek", "strona", "ilosc", "cena", "oplata_usd"])
    eq2 = equity(s, px)
    if halted and not s["pos"]:
        s["peak"] = eq2   # po stopie liczymy szczyt od nowa
    json.dump(s, open(state_file, "w"), indent=1)
    log(f"{a.tag}_equity.csv", [now, round(eq2, 2)], ["czas", "saldo_usd"])
    print(f"\n[{a.tag}] Saldo wirtualne: ${eq2:,.2f} (start ${START_USD:,.0f}, {(eq2/START_USD-1)*100:+.2f}%), "
          f"ekspozycja {gross*scale:.2f}x")
    top = sorted(s["pos"].items(), key=lambda kv: -abs(kv[1] * px.get(kv[0], 0)))[:12]
    for c, sz in top:
        print(f"  {'LONG ' if sz > 0 else 'SHORT'} {c:<12} ${abs(sz*px[c]):>9,.2f}")
    print("\nUwaga: funding nie jest liczony; ceny to ceny srednie (mid).")


if __name__ == "__main__":
    main()
