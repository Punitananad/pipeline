import requests
import pickle
import sys
import json

# ==============================
# CONFIG
# ==============================

COOKIE_FILE = "sensibull_cookies.pkl"

API_URL = "https://oxide.sensibull.com/v1/compute/2/oi_graphs/oi_chart"

HEADERS = {
    "accept": "application/json",
    "content-type": "application/json",
    "user-agent": "Mozilla/5.0",
    "origin": "https://web.sensibull.com",
    "referer": "https://web.sensibull.com/"
}

PAYLOAD = {
    "underlying": "JUBLFOOD",   # IMPORTANT
    "segment": "EQ",
    "strikes": 10,
    "expiry": None
}

# ==============================
# HELPERS
# ==============================

def to_cr(value):
    return round(value / 1e7, 2)

def load_cookies(session):
    with open(COOKIE_FILE, "rb") as f:
        cookies = pickle.load(f)

    for c in cookies:
        session.cookies.set(
            name=c["name"],
            value=c["value"],
            domain=c.get("domain"),
            path=c.get("path", "/")
        )

    print("✅ Cookies loaded (logged-in session reused)")

# ==============================
# CORE LOGIC
# ==============================

def fetch_oi():
    session = requests.Session()
    session.headers.update(HEADERS)
    load_cookies(session)

    resp = session.post(API_URL, json=PAYLOAD, timeout=15)

    print("HTTP STATUS:", resp.status_code)

    if resp.status_code != 200:
        print("❌ Request failed")
        print(resp.text[:300])
        sys.exit(1)

    data = resp.json()

    # ---- SAFE PARSING (NO ASSUMPTIONS) ----
    if "data" in data and "total_call_oi" in data["data"]:
        call_oi = data["data"]["total_call_oi"]
        put_oi  = data["data"]["total_put_oi"]

    elif "result" in data and "summary" in data["result"]:
        call_oi = data["result"]["summary"]["total_call_oi"]
        put_oi  = data["result"]["summary"]["total_put_oi"]

    else:
        print("❌ Unexpected response structure")
        print(json.dumps(data, indent=2))
        sys.exit(1)

    return call_oi, put_oi

# ==============================
# MAIN
# ==============================

if __name__ == "__main__":
    call_oi, put_oi = fetch_oi()

    print("\n==============================")
    print("📊 RELIANCE OI (Sensibull)")
    print("==============================")
    print(f"Call OI : {to_cr(call_oi)} Cr")
    print(f"Put  OI : {to_cr(put_oi)} Cr")
    print(f"PCR     : {round(put_oi / call_oi, 2)}")
    print("==============================")
