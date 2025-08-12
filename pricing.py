import numpy as np
from tcgplayer_api import get_tcgplayer_token, search_product, get_product_pricing
from ebay_api import find_completed_items

def aggregate_prices(pricing_data):
    """Normalizes and aggregates prices from all sources."""
    all_prices = []

    # Extract TCGplayer embedded prices
    if "ptcg_embedded" in pricing_data:
        for price_type, data in pricing_data["ptcg_embedded"].items():
            if data and data.get('market'):
                    all_prices.append(data['market'])

    # Extract TCGplayer API prices
    if "tcgplayer_api" in pricing_data:
        for price_info in pricing_data["tcgplayer_api"]:
            if price_info.get("marketPrice"):
                all_prices.append(price_info["marketPrice"])

    # Extract and clean eBay prices
    if "ebay_sold" in pricing_data and pricing_data["ebay_sold"]:
        ebay_prices = pricing_data["ebay_sold"]
        # Trim outliers using 10th-90th percentile
        if len(ebay_prices) >= 10:
            lower_bound = np.percentile(ebay_prices, 10)
            upper_bound = np.percentile(ebay_prices, 90)
            cleaned_prices = [p for p in ebay_prices if lower_bound <= p <= upper_bound]
            all_prices.extend(cleaned_prices)
        else:
            all_prices.extend(ebay_prices)

    if not all_prices:
        return {}

    return {
        "low": round(min(all_prices), 2),
        "mid": round(np.median(all_prices), 2),
        "high": round(max(all_prices), 2),
        "count": len(all_prices)
    }

def run_pricing_engine(card_data, api_keys):
    """
    Orchestrates fetching prices from all available sources.
    `api_keys` is a dict with keys: 'tcgplayer_public', 'tcgplayer_private', 'ebay_app_id'
    """
    results = {}
    card_name = card_data.get("name")
    set_name = card_data.get("set", {}).get("name")

    # 1. Pokémon TCG API Embedded Prices
    if card_data.get("tcgplayer", {}).get("prices"):
        results["ptcg_embedded"] = card_data["tcgplayer"]["prices"]

    # 2. TCGplayer API
    tcg_public = api_keys.get("tcgplayer_public")
    tcg_private = api_keys.get("tcgplayer_private")
    if tcg_public and tcg_private:
        token = get_tcgplayer_token(tcg_public, tcg_private)
        if token:
            product = search_product(token, card_name, set_name)
            if product and product.get("productId"):
                pricing = get_product_pricing(token, product["productId"])
                if pricing:
                    results["tcgplayer_api"] = pricing

    # 3. eBay Finding API
    ebay_app_id = api_keys.get("ebay_app_id")
    if ebay_app_id:
        query = f"{card_name} {set_name}"
        filters = {"exclude_auctions": True, "min_price": "1"}
        prices = find_completed_items(ebay_app_id, query, filters)
        if prices:
            results["ebay_sold"] = prices

    aggregated = aggregate_prices(results)
    return results, aggregated
