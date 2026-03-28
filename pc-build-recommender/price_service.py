import requests
import json
import os
import time
import re

# ======================================
# CONFIG
# ======================================
SERPER_API_KEY = "934005e4b90dcdf77dc9716e29d8d3192482fa6d"
CACHE_FILE = "price_cache.json"
CACHE_TTL = 60 * 24 * 60 * 60  # 60 days

# ======================================
# FALLBACK PRICES (SAFETY NET)
# ======================================
FALLBACK_PRICES = {
    "AMD Ryzen 5 5600X": 14500,
    "Intel Core i5 12400F": 12000,
    "NVIDIA RTX 3060": 28000,
    "AMD RX 6600": 30000,
    "16GB DDR4 RAM": 2800,
    "32GB DDR5 RAM": 8500,
    "1TB NVMe SSD": 4000,
    "2TB HDD": 6000
}

# ======================================
# CACHE LOAD
# ======================================
if os.path.exists(CACHE_FILE):
    with open(CACHE_FILE, "r") as f:
        CACHE = json.load(f)
else:
    CACHE = {}

def save_cache():
    with open(CACHE_FILE, "w") as f:
        json.dump(CACHE, f, indent=2)

# ======================================
# PRICE EXTRACTION (ROBUST)
# ======================================
def extract_prices(text, component_name):
    prices = []
    text = text.lower()

    # Ignore EMI / subscription prices
    if any(w in text for w in ["emi", "per month", "/month", "subscription"]):
        return prices

    matches = re.findall(r"₹\s?[\d,\.]+", text)

    for m in matches:
        try:
            raw = m.replace("₹", "").replace(",", "").strip()

            # Handle lakh / L formats
            if "lakh" in text or re.search(r"\d+l", text):
                price = int(float(raw)) * 100000
            else:
                price = int(float(raw))

            name = component_name.lower()

            # -------------------------------
            # COMPONENT-AWARE VALIDATION
            # -------------------------------
            if ("rtx" in name or "rx" in name) and price < 10000:
                continue

            if ("ryzen" in name or "intel" in name) and price < 5000:
                continue

            if price < 1000 or price > 200000:
                continue

            prices.append(price)

        except:
            pass

    return prices

# ======================================
# MAIN FETCH FUNCTION
# ======================================
def fetch_component_data(component_name):
    now = time.time()

    # Use weekly cache
    if component_name in CACHE:
        if now - CACHE[component_name]["time"] < CACHE_TTL:
            return CACHE[component_name]["price"], CACHE[component_name]["rating"]

    prices = []
    rating_signal = 0

    # -------- SERPER SEARCH --------
    try:
        response = requests.post(
            "https://google.serper.dev/search",
            headers={
                "X-API-KEY": SERPER_API_KEY,
                "Content-Type": "application/json"
            },
            json={
                "q": f"{component_name} price India buy",
                "num": 10
            },
            timeout=10
        ).json()
    except Exception as e:
        print("API error:", e)
        response = {}

    # -------- PARSE RESULTS --------
    for item in response.get("organic", []):
        snippet = item.get("snippet", "")
        snippet_lower = snippet.lower()

        prices.extend(extract_prices(snippet, component_name))

        if any(w in snippet_lower for w in [
            "amazon", "flipkart", "rating", "review", "stars"
        ]):
            rating_signal += 1

    # -------- FINAL PRICE --------
    if prices:
        price = min(prices)
    else:
        price = FALLBACK_PRICES.get(component_name, 99999)

    # Rating range: 3.0 – 4.8
    rating = round(min(4.8, 3.0 + rating_signal * 0.3), 1)

    CACHE[component_name] = {
        "price": price,
        "rating": rating,
        "time": now
    }
    save_cache()

    return price, rating
