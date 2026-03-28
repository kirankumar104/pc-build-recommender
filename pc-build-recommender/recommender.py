import pandas as pd

# =====================================
# CATEGORY WEIGHTS (INTELLIGENCE CORE)
# =====================================
CATEGORY_PROFILE = {
    "gaming": {
        "gpu": 0.45,
        "cpu": 0.25,
        "ram": 0.20,
        "storage": 0.10,
        "min_ram": 16,
        "avoid_hdd_budget": 40000
    },
    "video_editing": {
        "gpu": 0.25,
        "cpu": 0.40,
        "ram": 0.25,
        "storage": 0.10,
        "min_ram": 32,
        "avoid_hdd_budget": 30000
    },
    "professional": {
        "gpu": 0.20,
        "cpu": 0.40,
        "ram": 0.25,
        "storage": 0.15,
        "min_ram": 16,
        "avoid_hdd_budget": 30000
    },
    "education": {
        "gpu": 0.15,
        "cpu": 0.35,
        "ram": 0.30,
        "storage": 0.20,
        "min_ram": 8,
        "avoid_hdd_budget": 60000
    }
}

# =====================================
# HELPERS
# =====================================
def ram_size(ram):
    for s in [64, 32, 16, 8, 4]:
        if f"{s}gb" in ram.lower():
            return s
    return 0

def is_hdd(storage):
    return "hdd" in storage.lower()

# =====================================
# ADVANCED RECOMMENDER
# =====================================
def recommend(builds, category, budget, top_n=3):

    if not builds:
        return pd.DataFrame()

    profile = CATEGORY_PROFILE.get(category, CATEGORY_PROFILE["gaming"])
    df = pd.DataFrame(builds)

    # -------------------------------
    # BASIC FILTERING
    # -------------------------------
    df = df[df["ram"].apply(lambda r: ram_size(r) >= profile["min_ram"])]

    if budget >= profile["avoid_hdd_budget"]:
        df = df[~df["storage"].apply(is_hdd)]

    if df.empty:
        return pd.DataFrame()

    # -------------------------------
    # NORMALIZED COMPONENT SCORES
    # -------------------------------
    df["cpu_score"] = df["rating"]
    df["gpu_score"] = df["rating"]
    df["ram_score"] = df["rating"]
    df["storage_score"] = df["rating"]

    # -------------------------------
    # BALANCE PENALTY
    # -------------------------------
    df["balance_penalty"] = abs(df["cpu_score"] - df["gpu_score"]) * 0.1

    # -------------------------------
    # CATEGORY WEIGHTED SCORE
    # -------------------------------
    df["category_score"] = (
        df["cpu_score"] * profile["cpu"] +
        df["gpu_score"] * profile["gpu"] +
        df["ram_score"] * profile["ram"] +
        df["storage_score"] * profile["storage"] -
        df["balance_penalty"]
    )

    # -------------------------------
    # BUDGET CLOSENESS SCORE
    # -------------------------------
    df["budget_score"] = 1 - abs(df["price"] - budget) / budget

    # -------------------------------
    # FINAL SCORE
    # -------------------------------
    df["final_score"] = (
        0.65 * df["category_score"] +
        0.35 * df["budget_score"]
    )

    # -------------------------------
    # TARGETED PRICE BANDS
    # -------------------------------
    targets = [
        budget,
        int(budget * 0.94),
        int(budget * 0.85)
    ]

    selected = []
    used = set()

    for target in targets:
        df["price_diff"] = abs(df["price"] - target)

        candidate = df[
            (df["price"] <= budget) &
            (~df.index.isin(used))
        ].sort_values(
            ["price_diff", "final_score"],
            ascending=[True, False]
        ).head(1)

        if not candidate.empty:
            idx = candidate.index[0]
            used.add(idx)
            selected.append(candidate.loc[idx])

    if not selected:
        return pd.DataFrame()

    result = pd.DataFrame(selected)

    result["price_real"] = result["price"]
    result["rating_real"] = result["rating"]

    return result[
        ["cpu", "gpu", "ram", "storage", "price_real", "rating_real"]
    ]
