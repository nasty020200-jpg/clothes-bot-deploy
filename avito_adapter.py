import asyncio
import sys
import os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, quote

from dto import AvitoConfig 
from bot_models import Base, Preset, User    
from parser_cls import AvitoParse

def _build_avito_url(keyword: str | None, price_min: int | None, price_max: int | None):
    base = "https://www.avito.ru/rossiya/odezhda_obuv_aksessuary"
    params: dict = {}
    if keyword:
        params["q"] = keyword
    if price_min:
        params["pmin"] = price_min
    if price_max:
        params["pmax"] = price_max
    if params:
        return f"{base}?{urlencode(params)}"
    return base


class _CollectingAvitoParse:
    def __init__(self, config: AvitoConfig):
        from parser_cls import AvitoParse 
        self._collected = []
        self._parser = AvitoParse(config=config)

        original_save = self._parser._AvitoParse__save_viewed

        def _mock_save(ads) -> None:
            self._collected.extend(ads)
            original_save(ads)

        self._parser._AvitoParse__save_viewed = _mock_save

        self._parser._send_to_tg = lambda ads: None

    def run(self):
        self._parser.parse()
        return self._collected


def _sync_search_avito(
    keyword: str | None,
    price_min: int | None,
    price_max: int | None,
) -> list[dict]:
    url = _build_avito_url(keyword, price_min, price_max)

    config = AvitoConfig(
        urls=[url],
        count=1,               
        one_time_start=True,   
        min_price=price_min or 0,
        max_price=price_max or 999_999_999,
        keys_word_white_list=[keyword] if keyword else [],
        pause_between_links=0,
        pause_general=0,
        ignore_reserv=False,
        ignore_promotion=False,
        proxy_string="", 
        proxy_change_url="",
    )

    collector = _CollectingAvitoParse(config=config)
    items = collector.run()

    results = []
    for item in items:
        try:
            price_val = item.priceDetailed.value if item.priceDetailed else 0
            price_display = f"{price_val:,} ₽".replace(",", " ")
            image_url = ""
            if item.gallery and item.gallery.imageUrl:
                image_url = str(item.gallery.imageUrl)

            results.append({
                "title":     item.title or "Без названия",
                "price":     price_display,
                "price_int": price_val,
                "brand":     item.sellerId or "",
                "url":       f"https://avito.ru/{item.id}",
                "image_url": image_url,
            })
        except Exception:
            continue
    return results


async def search_avito(
    keyword: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
) -> list[dict]:
    loop = asyncio.get_event_loop()
    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(None, _sync_search_avito, keyword, price_min, price_max),
            timeout=60
        )
        return result
    except asyncio.TimeoutError:
        raise Exception("Авито не ответил за 1 минуту. Проверь VPN или прокси.")


def get_avito_categories(query: str) -> list[tuple[str, str]]:
    ALL_CATEGORIES = [
        ("odezhda_obuv_aksessuary", "Вся одежда и обувь"),
        ("muzhskaya_odezhda", "Мужская одежда"),
        ("zhenskaya_odezhda", "Женская одежда"),
        ("detskaya_odezhda", "Детская одежда"),
        ("obuv", "Обувь"),
        ("sumki_i_aksessuary", "Сумки и аксессуары"),
        ("sportivnaya_odezhda", "Спортивная одежда"),
        ("golovnye_ubory", "Головные уборы"),
    ]
    q = query.lower()
    filtered = [(slug, name) for slug, name in ALL_CATEGORIES if q in name.lower() or q in slug.lower()]
    return filtered or ALL_CATEGORIES
