import itertools

MAX_INVALID_PRICE = 90000
BUDGET_BUFFER = 1.05

def generate_builds(db, budget):
    builds = []

    effective_budget = int(budget * BUDGET_BUFFER)
    min_budget_usage = int(budget * 0.6)  # ✅ MUST use at least 60%

    for cpu, gpu, ram, storage in itertools.product(
        db["cpu"].items(),
        db["gpu"].items(),
        db["ram"].items(),
        db["storage"].items()
    ):
        prices = [
            cpu[1]["price"],
            gpu[1]["price"],
            ram[1]["price"],
            storage[1]["price"]
        ]

        # ❌ Skip invalid prices
        if any(p >= MAX_INVALID_PRICE for p in prices):
            continue

        total_price = sum(prices)

        # ❌ Too cheap for given budget (prevents silly builds)
        if total_price < min_budget_usage:
            continue

        # ❌ Exceeds budget
        if total_price > effective_budget:
            continue

        # ❌ Gaming logic: avoid HDD if budget allows SSD
        if budget >= 40000 and "hdd" in storage[0].lower():
            continue

        builds.append({
            "cpu": cpu[0],
            "gpu": gpu[0],
            "ram": ram[0],
            "storage": storage[0],
            "price": total_price,
            "rating": round(
                (cpu[1]["rating"] +
                 gpu[1]["rating"] +
                 ram[1]["rating"] +
                 storage[1]["rating"]) / 4, 2
            )
        })

    return builds
