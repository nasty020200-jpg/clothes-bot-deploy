from fruitsfamily_parser import FruitsFamilyParser, CATEGORY_MAP 

CATEGORY_RU: dict[str, str] = {
    "198,133,26,28,29,132,134,3227,31,185,34,30,84":       "Верхняя одежда",
    "1,6,5,4,2,3,172,7,8,9,65":        "Верх (рубашки, толстовки)",
    "14,11,12,16,146,15,14,13,18,17,75":     "Низ (брюки, юбки)",
    "35,36,37,41,38,39,40,94":       "Обувь",
    "46,43,42,44,118":        "Сумки",
    "59,55,57,205,58,56,202,106": "Аксессуары",
    "208,209,210,211,,212":       "Товары",
}


def search_categories(query: str):
    query_lower = query.lower()
    results = []
    for slug, ru_name in CATEGORY_RU.items():
        if query_lower in slug.lower() or query_lower in ru_name.lower():
            results.append((slug, ru_name))
    if not results:
        results = list(CATEGORY_RU.items())
    return results


async def search_fruitsfamily(
    keyword: str | None = None,
    category: str | None = None,
    brand: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
    scroll_times: int = 5,
):
    parser = FruitsFamilyParser(
        keyword=keyword,
        category=category,
        brand=brand,
        price_min=price_min,
        price_max=price_max,
        scroll_times=scroll_times,
        headless=True,
    )
    raw = await parser.run()

    results = []
    for item in raw:
        price_int = item.get("price_int")
        price_str = item.get("price", "")
        if price_int:
            price_display = f"{price_int:,}₩".replace(",", " ")
        else:
            price_display = price_str or "Цена не указана"

        results.append({
            "title":     item.get("title") or "Без названия",
            "price":     price_display,
            "price_int": price_int,
            "brand":     item.get("brand") or "",
            "url":       item.get("product_url", ""),
            "image_url": item.get("image_url") or "",
        })
    return results
