import requests
import logging

logger = logging.getLogger(__name__)

EBAY_FINDING_API_URL = "https://svcs.ebay.com/services/search/FindingService/v1"

def find_completed_items(app_id, query, filters=None):
    """
    Finds completed and sold items on eBay using the Finding API.
    """
    if not app_id:
        return None

    headers = {
        "X-EBAY-SOA-SECURITY-APPNAME": app_id,
    }

    params = {
        "OPERATION-NAME": "findCompletedItems",
        "SERVICE-VERSION": "1.13.0",
        "RESPONSE-DATA-FORMAT": "JSON",
        "keywords": query,
        "itemFilter(0).name": "SoldItemsOnly",
        "itemFilter(0).value": "true",
        "sortOrder": "PricePlusShippingLowest",
        "paginationInput.entriesPerPage": "25",
    }

    filter_index = 1
    if filters:
        if filters.get("exclude_auctions"):
            params[f"itemFilter({filter_index}).name"] = "ListingType"
            params[f"itemFilter({filter_index}).value(0)"] = "FixedPrice"
            params[f"itemFilter({filter_index}).value(1)"] = "StoreInventory"
            filter_index += 1
        if filters.get("min_price"):
            params[f"itemFilter({filter_index}).name"] = "MinPrice"
            params[f"itemFilter({filter_index}).value"] = filters["min_price"]
            filter_index += 1
        if filters.get("max_price"):
            params[f"itemFilter({filter_index}).name"] = "MaxPrice"
            params[f"itemFilter({filter_index}).value"] = filters["max_price"]
            filter_index += 1

    try:
        response = requests.get(EBAY_FINDING_API_URL, headers=headers, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()

        if data.get("findCompletedItemsResponse", [{}])[0].get("ack", ["Failure"])[0] != "Success":
            error = data.get("findCompletedItemsResponse", [{}])[0].get("errorMessage", [{}])[0].get("error", [{}])[0]
            logger.warning(f"eBay API Error: {error.get('message', ['Unknown error'])[0]}")
            return None

        items = data.get("findCompletedItemsResponse", [{}])[0].get("searchResult", [{}])[0].get("item", [])
        prices = [float(item["sellingStatus"][0]["currentPrice"][0]["__value__"]) for item in items]
        return prices

    except requests.exceptions.RequestException as e:
        logger.warning(f"eBay API request failed: {e}")
        return None
    except (KeyError, IndexError) as e:
        logger.warning(f"Failed to parse eBay API response: {e}")
        return None
