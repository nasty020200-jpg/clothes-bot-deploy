import httpx
from mercari_jp_parser import MercariJPParser

CATEGORY_RU: dict[str, str] = {
    "1":  "Женская одежда",
    "2":  "Мужская одежда",
    "3":  "Дети",
    "4":  "Дом",
    "5":  "Хэндмейд",
    "6":  "Развлечения",
    "7":  "Игрушки / Игры",
    "8":  "Спорт",
    "9":  "Билеты",
    "10": "Книги / Музыка",
    "11": "Антиквариат",
    "12": "Еда / Напитки",
    "13": "Косметика",
    "14": "Электроника",
    "15": "Авто / Мото",
    "17": "Прочее",
}

_MERCARI_HEADERS = {
    "Referer": "https://jp.mercari.com/",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
}


def search_mercari_categories(query: str) -> list[tuple[str, str]]:
    q = query.lower()
    results = [(k, v) for k, v in CATEGORY_RU.items() if q in v.lower()]
    return results or list(CATEGORY_RU.items())


async def download_mercari_photo(url: str) -> bytes | None:
    if not url:
        return None
    try:
        async with httpx.AsyncClient(
            timeout=10,
            headers=_MERCARI_HEADERS,
            follow_redirects=True,
        ) as client:
            r = await client.get(url)
            if r.status_code == 200 and len(r.content) > 1000:
                return r.content
    except Exception:
        pass
    return None


def _normalize_image_url(img) -> str:
    if isinstance(img, dict):
        img = img.get("url") or img.get("thumbnail") or ""
    if not img or not isinstance(img, str):
        return ""
    if img.startswith("//"):
        img = "https:" + img
    if not img.startswith("http"):
        return ""
    img = img.replace("/thumb/item/webp/", "/item/detail/orig/photos/")
    img = img.replace(".webp", ".jpg")
    return img


async def search_mercari(
    keyword: str | None = None,
    category: str | None = None,
    brand: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
) -> list[dict]:
    parser = MercariJPParser(
        keyword=keyword or "",
        brand=brand,
        category=category,
        price_min=price_min,
        price_max=price_max,
        headless=True,
    )
    raw = await parser.run()

    results = []
    for item in raw:
        price_val = item.get("price_jpy")
        price_display = item.get("price") or (f"¥{price_val:,}" if price_val else "Цена не указана")
        image_url = _normalize_image_url(item.get("image_url") or "")

        results.append({
            "title":     item.get("name") or "Без названия",
            "price":     price_display,
            "price_int": price_val,
            "brand":     item.get("brand") or "",
            "url":       item.get("item_url") or "",
            "image_url": image_url,
        })
    return results