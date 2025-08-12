import requests
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

POKEMON_TCG_API_URL = "https://api.pokemontcg.io/v2/cards"

def get_cards(page=1, query=None, api_key=None):
    """
    Fetches a page of cards from the Pokémon TCG API.
    """
    params = {"page": page, "pageSize": 250}
    if query:
        params["q"] = query

    headers = {"X-Api-Key": api_key} if api_key else {}

    try:
        response = requests.get(POKEMON_TCG_API_URL, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"API Error fetching pokemon tcg cards: {e}")
        return None
