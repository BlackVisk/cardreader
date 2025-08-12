import requests
import logging
import time

logger = logging.getLogger(__name__)

TCGPLAYER_API_URL = "https://api.tcgplayer.com/v2"

# A simple in-memory cache for the token
TOKEN_CACHE = {
    "token": None,
    "expires_at": 0
}

def get_tcgplayer_token(public_key, private_key):
    """Gets an access token from the TCGplayer API, with in-memory caching."""
    if not public_key or not private_key:
        return None

    now = time.time()
    if TOKEN_CACHE["token"] and now < TOKEN_CACHE["expires_at"]:
        return TOKEN_CACHE["token"]

    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    payload = f"grant_type=client_credentials&client_id={public_key}&client_secret={private_key}"

    try:
        response = requests.post(f"{TCGPLAYER_API_URL}/token", headers=headers, data=payload, timeout=10)
        response.raise_for_status()
        token_data = response.json()

        TOKEN_CACHE["token"] = token_data.get("access_token")
        # The token expires in seconds, let's cache it for a slightly shorter time
        TOKEN_CACHE["expires_at"] = now + token_data.get("expires_in", 3600) - 60

        return TOKEN_CACHE["token"]
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to get TCGplayer token: {e}")
        return None

def search_product(token, card_name, set_name):
    """Searches for a product (card) on TCGplayer."""
    if not token:
        return None

    headers = {"Authorization": f"Bearer {token}"}
    params = {
        "q": card_name,
        "category": "Pokemon",
        "productTypes": "Cards",
        "limit": 10
    }

    try:
        response = requests.get(f"{TCGPLAYER_API_URL}/catalog/products", headers=headers, params=params, timeout=10)
        response.raise_for_status()
        results = response.json().get("results", [])

        for result in results:
            if set_name.lower() in result.get("setName", "").lower():
                return result
        return results[0] if results else None

    except requests.exceptions.RequestException as e:
        logger.warning(f"TCGplayer product search failed: {e}")
        return None

def get_product_pricing(token, product_id):
    """Gets pricing information for a specific TCGplayer product ID."""
    if not token or not product_id:
        return None

    headers = {"Authorization": f"Bearer {token}"}

    try:
        response = requests.get(f"{TCGPLAYER_API_URL}/pricing/product/{product_id}", headers=headers, timeout=10)
        response.raise_for_status()
        pricing_data = response.json().get("results", [])
        return pricing_data
    except requests.exceptions.RequestException as e:
        logger.warning(f"TCGplayer pricing fetch failed: {e}")
        return None
