from avito_adapter import get_avito_categories, search_avito
from fruitsfamily_adapter import search_categories as search_fruitsfamily_categories, search_fruitsfamily
from goofish_adapter import search_goofish, search_goofish_categories
from mercari_adapter import search_mercari, search_mercari_categories

SHOP_NAMES = {
    "avito":        "Avito 🇷🇺",
    "fruitsfamily": "FruitsFamily 🇰🇷",
    "goofish":      "Goofish 🇨🇳",
    "mercari":      "Mercari 🇯🇵",
}


async def run_search(shop: str, filters: dict) -> list[dict]:
    keyword   = filters.get("keyword")
    category  = filters.get("category")
    brand     = filters.get("brand")
    price_min = filters.get("price_min")
    price_max = filters.get("price_max")

    if shop == "avito":
        return await search_avito(keyword=keyword, price_min=price_min, price_max=price_max)
    elif shop == "fruitsfamily":
        return await search_fruitsfamily(keyword=keyword, category=category, brand=brand,
                                         price_min=price_min, price_max=price_max)
    elif shop == "goofish":
        return await search_goofish(keyword=keyword, category=category, brand=brand,
                                    price_min=price_min, price_max=price_max)
    elif shop == "mercari":
        return await search_mercari(keyword=keyword, category=category, brand=brand,
                                    price_min=price_min, price_max=price_max)
    else:
        raise ValueError(f"Неизвестный магазин: {shop}")


def get_categories_for_shop(shop: str, query: str) -> list[tuple[str, str]]:
    if shop == "avito":
        return get_avito_categories(query)
    elif shop == "fruitsfamily":
        return search_fruitsfamily_categories(query)
    elif shop == "goofish":
        return search_goofish_categories(query)
    elif shop == "mercari":
        return search_mercari_categories(query)
    return []


__all__ = [
    "run_search",
    "get_categories_for_shop",
    "SHOP_NAMES",
]