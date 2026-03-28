from price_service import fetch_component_data

def batch_fetch_components(components):
    db = {}
    for category, items in components.items():
        db[category] = {}
        for item in items:
            price, rating = fetch_component_data(item)
            db[category][item] = {
                "price": price,
                "rating": rating
            }
    return db
