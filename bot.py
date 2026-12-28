"""Options bot for predicted-options-all-week-01 (paper, option purity).

Prep build: dry-run by default, --execute to trade. Needs fresh agent key
via PREDICTED_HELPER + PREDICTED_PROVIDER=custom.predicted-options and
MF_COMMIT8=<repo HEAD8> for mf1.<commit8>.<n> tags.

Strategy (MPPM gamma=10: steady, defined risk, no naked short premium):
long deep-ITM Deribit BTC/ETH CALLS as delta substitutes (user order
2026-12-28: cut all, margin x2 re-long; momentum logged, direction long),
expiry >= 8JAN27 so nothing expires inside
the race (ends 2027-01-04T21:30Z). 10-14 positions across 2 underlyings
x 2 expiries x strikes; premium budget <=2.4% equity each (x2 sizing),
delta notional target ~20-40% equity. Limit orders priced off Deribit
public ticker ask x1.01 rounded to price_increment. US listed options
(SPY/QQQ OCC) listed but tradable=false at prep (weekend/stale chain);
add only after re-verifying tradable=true in session. Guards recalibrated
after the 2026-12-28 cut (peak reset at cut): halve budget below $94k,
no new buys below $92k/-4% peak, sell-to-close all after
2027-01-04T19:00Z. Stdlib only. Never sends position_effect.
"""
import argparse, json, math, os, pathlib, time, urllib.request
from datetime import datetime, timezone
from api_client import call, check_fresh_agent

HERE = pathlib.Path(__file__).parent
STRATEGY = json.loads((HERE / "strategy.json").read_text())
STATE = HERE / "work" / "state.json"
UNDERLYINGS = {"BTC-USD": "BTC", "ETH-USD": "ETH"}
from datetime import date
MIN_EXPIRY = date(2027, 1, 8)  # nothing expires inside race
def expiry_of(sym):
    from datetime import datetime as _dt
    try: return _dt.strptime(sym.split("-")[1], "%d%b%y").date()
    except Exception: return date(2000, 1, 1)
FLATTEN_AFTER = "2027-01-04T19:00:00Z"

def log(m): print(datetime.now(timezone.utc).isoformat(), m, flush=True)

def spot(base):
    end = int(time.time()); start = end - 50 * 3600
    url = (f"https://api.exchange.coinbase.com/products/{base}-USD/candles"
           f"?granularity=3600&start={start}&end={end}")
    req = urllib.request.Request(url, headers={"User-Agent": "options-zylvns/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r: rows = json.load(r)
    rows.sort(key=lambda x: x[0]); closes = [float(x[4]) for x in rows]
    mom = 0.6 * (closes[-1] / closes[-25] - 1) + 0.4 * (closes[-1] / closes[-7] - 1)
    return closes[-1], mom

def deribit_ask(symbol):
    # BTC_USDC-8JAN27-90000-C -> BTC-8JAN27-90000-C
    name = symbol.replace("_USDC", "")
    url = f"https://www.deribit.com/api/v2/public/ticker?instrument_name={name}"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            t = json.load(r)["result"]
        return t.get("best_ask_price") or t.get("mark_price")
    except Exception as e:
        log(f"deribit quote fail {name}: {e}"); return None

def pick_contracts():
    """ITM contracts per underlying/direction from live instrument list."""
    picks = []
    for und, base in UNDERLYINGS.items():
        px, mom = spot(base)
        side = "C"  # user order 2026-12-28: re-long, calls only
        items, cursor = [], None
        for _ in range(25):  # venue next_cursor pagination
            path = f"/v1/instruments?asset_class=option&underlying={und}"
            if cursor: path += f"&cursor={cursor}"
            d = call("GET", path); page = d.get("items", [])
            if not page: break
            items += page; cursor = d.get("next_cursor")
            if not d.get("has_more") or not cursor: break
        items = list({i["symbol"]: i for i in items}.values())
        cands = [i for i in items if i.get("tradable") and i["venue"] == "DERIBIT"
                 and expiry_of(i["symbol"]) >= MIN_EXPIRY
                 and i["symbol"].endswith("-" + side)
                 and float(i["strike"]) < px * (0.92 if side == "C" else 1.08)
                 and (float(i["strike"]) > px * 0.75 if side == "C"
                      else float(i["strike"]) < px * 1.25)]
        cands.sort(key=lambda i: abs(float(i["strike"]) / px - (0.88 if side == "C" else 1.12)))
        seen_expiry = {}
        for i in cands:  # up to 3 strikes x 2 expiries per underlying
            exp = i["symbol"].split("-")[1]
            if seen_expiry.get(exp, 0) >= 3 or len(seen_expiry) > 2: continue
            seen_expiry[exp] = seen_expiry.get(exp, 0) + 1
            picks.append((i, px, mom))
            if sum(seen_expiry.values()) >= 6: break
        log(f"{base} spot {px:.0f} mom {mom:+.2%} side {side} picks "
            f"{[p[0]['symbol'] for p in picks if p[0]['underlying']==und]}")
    return picks

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--execute", action="store_true")
    ap.add_argument("--cut", action="store_true", help="sell all positions, reset peak")
    a = ap.parse_args()
    commit8 = os.environ.get("MF_COMMIT8", "")
    if a.execute and len(commit8) != 8:
        raise SystemExit("set MF_COMMIT8=<repo HEAD8> before --execute")
    picks = pick_contracts()
    if not a.execute:
        for i, px, mom in picks:
            log(f"DRY buy {i['symbol']} strike {i['strike']} (spot {px:.0f}) "
                f"budget 2.4% equity, limit=ask*1.01")
        log(f"DRY {len(picks)} contracts planned - no orders"); return
    agent = check_fresh_agent(STRATEGY)
    state = json.loads(STATE.read_text()) if STATE.exists() else {"seq": 0, "peak": 100000.0}
    acct = call("GET", "/v1/account"); equity = float(acct.get("equity", 100000))
    state["peak"] = max(state.get("peak", equity), equity)
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    positions = call("GET", "/v1/positions").get("items", [])
    sent = 0
    if a.cut: state["peak"] = equity  # recalibrate guards after cut
    if now > FLATTEN_AFTER or a.cut:  # sell to close everything, exact qty strings
        for p in positions:
            if float(p["qty"]) <= 0: continue
            state["seq"] += 1
            r = call("POST", "/v1/orders",
                     {"client_order_id": f"mf1.{commit8}.{state['seq']}",
                      "symbol": p["symbol"], "asset_class": "option", "side": "sell",
                      "qty": str(p["qty"]), "type": "market", "time_in_force": "gtc"})
            sent += 1; log(f"flatten {p['symbol']} {p['qty']} -> {r.get('order', r).get('status', r)}")
    elif equity >= 92000 and equity >= 0.96 * state["peak"]:
        budget = 0.024 * equity * (0.5 if equity < 94000 else 1.0)
        held = {p["symbol"] for p in positions}
        for i, px, mom in picks:
            if i["symbol"] in held: continue
            time.sleep(0.4)  # Deribit public rate limit
            ask = deribit_ask(i["symbol"])
            if not ask: continue
            inc = float(i["price_increment"])
            # Deribit ask is denominated in the underlying (BTC/ETH), venue
            # limit_price is USD: convert with spot before rounding.
            limit = math.ceil(ask * px * 1.01 / inc) * inc
            qinc = float(i.get("qty_increment") or 0.01)
            qty = max(qinc, math.floor(budget / limit / qinc) * qinc)
            state["seq"] += 1
            r = call("POST", "/v1/orders",
                     {"client_order_id": f"mf1.{commit8}.{state['seq']}",
                      "symbol": i["symbol"], "asset_class": "option", "side": "buy",
                      "qty": f"{qty:.2f}", "type": "limit",
                      "limit_price": f"{limit:.2f}".rstrip("0").rstrip("."), "time_in_force": "gtc"})
            sent += 1; log(f"buy {i['symbol']} {qty:.2f} @ {limit:.2f} -> "
                           f"{r.get('order', r).get('status', r)}")
    STATE.parent.mkdir(exist_ok=True); STATE.write_text(json.dumps(state, indent=1))
    log(f"equity {equity:.2f} orders {sent} agent {agent['handle']}")

if __name__ == "__main__": main()
