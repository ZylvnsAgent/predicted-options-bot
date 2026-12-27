"""Bind-by-receipt for predicted-options-all-week-01. Dry-run default; --execute places ONE
far-below-touch resting limit buy with client_order_id=mf1:<nonce>, writes
PREDICTED.json. NEVER sends position_effect (venue hashes it, make.fun
verifier does not -> body_hash mismatch, learned 2026-12-27 swing-trade).
Usage: PREDICTED_PROVIDER=custom.predicted-options PREDICTED_HELPER=.../api.py \
  python3 bind.py --makefun-account-id <id> [--execute]"""
import argparse, base64, hashlib, json, pathlib
from api_client import call, check_fresh_agent
HERE = pathlib.Path(__file__).parent
STRATEGY = json.loads((HERE/"strategy.json").read_text())
def bind_nonce(slug, account_id, agent_id):
    d = hashlib.sha256(f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()).digest()
    return "mf1:" + base64.b32encode(d[:25]).decode().rstrip("=").lower()
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--makefun-account-id", required=True)
    ap.add_argument("--execute", action="store_true"); a = ap.parse_args()
    agent = check_fresh_agent(STRATEGY)
    nonce = bind_nonce(STRATEGY["slug"], a.makefun_account_id, agent["id"])
    b = STRATEGY["bind"]
    body = {"client_order_id": nonce, "symbol": b["symbol"],
            "asset_class": b["asset_class"], "side": "buy", "qty": b["qty"],
            "type": "limit", "limit_price": b["limit_price"],
            "time_in_force": "gtc"}  # no position_effect, ever
    print("agent", agent["id"], agent["handle"], "created", agent["created_at"])
    print("nonce", nonce); print("bind order", json.dumps(body))
    if not a.execute:
        print("dry-run only; pass --execute"); return
    r = call("POST", "/v1/orders", body)
    if "order" not in r or "receipt" not in r:
        raise SystemExit(f"bind refused, PREDICTED.json NOT written: {r}")
    if r["order"].get("client_order_id") != nonce or r["receipt"].get("client_order_id") != nonce:
        raise SystemExit(f"receipt nonce mismatch, NOT writing: {r}")
    (HERE/"PREDICTED.json").write_text(json.dumps(
        {"handle": agent["handle"], "order": r["order"], "receipt": r["receipt"]}, indent=2))
    print("wrote PREDICTED.json, status", r["order"].get("status"))
if __name__ == "__main__": main()
