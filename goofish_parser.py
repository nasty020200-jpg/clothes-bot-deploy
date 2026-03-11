import argparse
import asyncio
import json
import os
import re
from typing import Optional
from urllib.parse import quote, urlencode

try:
    from playwright.async_api import async_playwright, Page
except ImportError:
    raise SystemExit("Установите: pip install playwright && playwright install chromium")

try:
    from bs4 import BeautifulSoup
except ImportError:
    raise SystemExit("Установите: pip install beautifulsoup4")


BASE_URL = "https://www.goofish.com"
COOKIES_FILE = "goofish_cookies.json"

CATEGORY_MAP = {
    "50008161": "手机数码 (Телефоны/Электроника)",
    "50010867": "电脑办公 (Компьютеры)",
    "50006843": "服饰鞋包 (Одежда/Обувь/Сумки)",
    "50013895": "美妆护肤 (Косметика)",
    "50018814": "运动户外 (Спорт/Туризм)",
    "50008735": "图书文娱 (Книги/Игры)",
    "50022520": "家居家电 (Дом/Техника)",
    "50014815": "母婴 (Дети)",
    "50021840": "玩具模型 (Игрушки)",
    "50024034": "汽车用品 (Авто)",
}


def build_search_url(keyword: str, category: Optional[str],
                     price_min: Optional[int], price_max: Optional[int],
                     brand: Optional[str] = None) -> str:
    params = {}
    q_parts = []
    if brand:
        q_parts.append(brand)
    if keyword:
        q_parts.append(keyword)
    if q_parts:
        params["q"] = " ".join(q_parts)
    if category:
        params["categoryId"] = category
    if price_min is not None:
        params["priceStart"] = price_min
    if price_max is not None:
        params["priceEnd"] = price_max
    return f"{BASE_URL}/search?" + urlencode(params)


def parse_price(text: str) -> Optional[float]:
    """¥1,299.00 → 1299.0 или '1299' → 1299.0"""
    if not text:
        return None
    clean = re.sub(r"[^\d.]", "", text)
    try:
        return float(clean)
    except ValueError:
        return None

def extract_price_from_array(price_arr) -> tuple[Optional[float], str]:
    if not isinstance(price_arr, list):
        val = parse_price(str(price_arr))
        return val, f"¥{val:.0f}" if val else str(price_arr)

    parts = []
    for part in price_arr:
        if isinstance(part, dict):
            t = part.get("type", "")
            text = part.get("text", "")
            if t in ("sign", "integer", "decimal", "dot"):
                parts.append(text)
    display = "".join(parts)
    val = parse_price(display)
    return val, display if display else ""


def extract_title_from_richTitle(rich_title) -> str:
    if not isinstance(rich_title, list):
        return str(rich_title) if rich_title else ""
    for part in rich_title:
        if isinstance(part, dict) and part.get("type") == "Text":
            data = part.get("data", {})
            if isinstance(data, dict):
                return data.get("text", "")
    return ""


def normalize_api_item(item: dict) -> Optional[dict]:
    try:
        if "cardData" in item:
            cd = item["cardData"]
            dp = cd.get("detailParams", {})
            if not dp:
                return None
            item_id = str(dp.get("itemId") or "")
            title   = dp.get("title") or ""
            price_val = parse_price(str(dp.get("soldPrice") or dp.get("firstPrice") or ""))
            img     = dp.get("picUrl") or ""
            seller  = dp.get("userNick") or ""
            city    = cd.get("city") or ""
            if seller and city:
                seller = f"{seller} ({city})"
            url = f"https://www.goofish.com/item?id={item_id}" if item_id else ""
            if not item_id and not title:
                return None
            return {
                "id":         item_id,
                "title":      title,
                "seller":     seller,
                "price_yuan": price_val,
                "price":      f"¥{price_val:.0f}" if price_val else "",
                "image_url":  img,
                "item_url":   url,
            }

        item_id = str(item.get("itemId") or item.get("id") or "")

        title = ""
        if "richTitle" in item:
            title = extract_title_from_richTitle(item["richTitle"])
        if not title:
            title = item.get("title") or item.get("subject") or item.get("name") or ""

        price_val, price_display = None, ""
        if "price" in item and isinstance(item["price"], list):
            price_val, price_display = extract_price_from_array(item["price"])
        if not price_val:
            for key in ("soldPrice", "priceText", "displayPrice", "firstPrice"):
                raw = item.get(key)
                if raw:
                    price_val = parse_price(str(raw))
                    price_display = f"¥{price_val:.0f}" if price_val else str(raw)
                    break

        img = item.get("picUrl") or item.get("pic") or item.get("image") or ""
        if isinstance(img, dict):
            img = img.get("url", "")

        seller = ""
        for path in [("seller", "nickName"), ("userInfo", "nickName")]:
            node = item
            for key in path:
                node = node.get(key) if isinstance(node, dict) else None
            if node:
                seller = str(node)
                break
        if not seller:
            seller = item.get("nickName") or item.get("sellerNick") or item.get("userNick") or ""

        url = f"https://www.goofish.com/item?id={item_id}" if item_id else ""

        if not title and not item_id:
            return None

        return {
            "id":         item_id,
            "title":      title,
            "seller":     seller,
            "price_yuan": price_val,
            "price":      price_display if price_display else (f"¥{price_val:.0f}" if price_val else ""),
            "image_url":  img if isinstance(img, str) else "",
            "item_url":   url,
        }
    except Exception:
        return None


def extract_items_from_json(data, depth=0) -> list[dict]:
    if depth > 6:
        return []
    results = []

    if isinstance(data, list):
        for el in data:
            if isinstance(el, dict):
                norm = normalize_api_item(el)
                if norm:
                    results.append(norm)
                else:
                    results.extend(extract_items_from_json(el, depth + 1))
        return results

    if isinstance(data, dict):
        for key in ["cardList", "itemList", "items", "data", "result", "list",
                    "searchItemList", "resultList", "content", "pageList"]:
            val = data.get(key)
            if isinstance(val, list) and val:
                found = extract_items_from_json(val, depth + 1)
                if found:
                    return found
        for val in data.values():
            if isinstance(val, (dict, list)):
                found = extract_items_from_json(val, depth + 1)
                if found:
                    return found
    return []


def _class_contains(tag, fragment: str) -> bool:
    classes = tag.get("class", [])
    return any(fragment in c for c in classes)


def parse_html_items(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    results = []
    seen = set()

    cards = soup.find_all("a", class_=re.compile(r"feeds-item-wrap--"))
    
    if not cards:
        cards = soup.find_all("a", href=re.compile(r"[?&]id=\d+"))

    for card in cards:
        href = card.get("href", "")
        m = re.search(r"[?&]id=(\d+)", href)
        if not m:
            continue
        item_id = m.group(1)
        if item_id in seen:
            continue
        seen.add(item_id)

        item_url = (BASE_URL + href if href.startswith("/")
                    else href if href.startswith("http")
                    else f"{BASE_URL}/item?id={item_id}")

        title = ""
        row1 = card.find(lambda t: t.name and _class_contains(t, "row1-wrap-title"))
        if row1:
            title = row1.get("title", "").strip()
        if not title:
            main_title = card.find(lambda t: t.name == "span" and _class_contains(t, "main-title"))
            if main_title:
                title = main_title.get_text(strip=True)
        if not title:
            candidates = [t.get_text(strip=True) for t in card.find_all(["span", "p"])
                          if len(t.get_text(strip=True)) > 8]
            title = max(candidates, key=len) if candidates else ""

        number_tag  = card.find("span", class_=re.compile(r"number--"))
        decimal_tag = card.find("span", class_=re.compile(r"decimal--"))
        price_str = ""
        if number_tag:
            num = number_tag.get_text(strip=True)
            dec = decimal_tag.get_text(strip=True).lstrip(".") if decimal_tag else ""
            price_str = num + (f".{dec}" if dec else "")
        price_val = parse_price(price_str) if price_str else None

        wants_tag = card.find(lambda t: t.name and _class_contains(t, "price-desc"))
        wants = wants_tag.get_text(strip=True) if wants_tag else ""

        seller_tag = card.find("p", class_=re.compile(r"seller-text--"))
        seller = seller_tag.get_text(strip=True) if seller_tag else ""

        img_tag = card.find("img", class_=re.compile(r"feeds-image--"))
        if not img_tag:
            img_tag = card.find("img")
        img_src = ""
        if img_tag:
            src = (
                img_tag.get("data-src") or
                img_tag.get("data-lazy-src") or
                img_tag.get("data-original") or
                img_tag.get("src", "")
            )
            if src and not src.startswith("data:"):
                if src.startswith("//"):
                    src = "https:" + src
                src = re.sub(r"\.jpg_.*", ".jpg", src)   
                src = re.sub(r"_\d+x\d+\.jpg", ".jpg", src)  
                src = re.sub(r"_\d+x\d+q\d+.*", "", src)     
                img_src = src

        results.append({
            "id":         item_id,
            "title":      title,
            "seller":     seller,
            "wants":      wants,
            "price_yuan": price_val,
            "price":      f"¥{price_val:.0f}" if price_val else "",
            "image_url":  img_src,
            "item_url":   item_url,
        })

    return results


def apply_filters(products, price_min, price_max, brand=None, keyword=None):
    result = []
    brand_lower = brand.lower() if brand else None
    keyword_lower = keyword.lower() if keyword else None
    for p in products:
        price = p.get("price_yuan")
        if price is not None:
            if price_min is not None and price < price_min:
                continue
            if price_max is not None and price > price_max:
                continue
        title_lower = (p.get("title") or "").lower()
        if brand_lower and brand_lower not in title_lower:
            continue
        if keyword_lower and keyword_lower.isascii() and keyword_lower not in title_lower:
            continue
        result.append(p)
    return result


class GoofishParser:
    def __init__(
        self,
        keyword: str = "",
        category: Optional[str] = None,
        price_min: Optional[int] = None,
        price_max: Optional[int] = None,
        brand: Optional[str] = None,
        scroll_times: int = 6,
        headless: bool = True,
        debug: bool = False,
        dump_api: bool = False,
    ):
        self.keyword      = keyword
        self.category     = category
        self.price_min    = price_min
        self.price_max    = price_max
        self.brand        = brand
        self.scroll_times = scroll_times
        self.headless     = headless
        self.debug        = debug
        self.dump_api     = dump_api

        self._intercepted: list[dict] = []
        self._api_hit = False
        self._dump_counter = 0

    async def _on_response(self, response):
        url = response.url
        is_search_api = "idlemtopsearch" in url or "mtopsearch" in url
        if not is_search_api and not any(kw in url for kw in ["mtop", "goofish", "xianyu"]):
            return
        if response.status != 200:
            return
        ct = response.headers.get("content-type", "")
        if "json" not in ct and "javascript" not in ct and "text" not in ct:
            return
        try:
            text = await response.text()
            if text.strip().startswith("{") or text.strip().startswith("["):
                data = json.loads(text)
            else:
                m = re.search(r"[a-zA-Z_$][a-zA-Z0-9_$]*\((.+)\)\s*;?\s*$", text, re.DOTALL)
                if m:
                    data = json.loads(m.group(1))
                else:
                    return
        except Exception:
            return

        if isinstance(data, dict):
            ret = data.get("ret", [])
            if isinstance(ret, list) and ret:
                first_ret = str(ret[0])
                if any(err in first_ret for err in ["ERROR", "FAIL", "SESSION", "RGV587"]):
                    if is_search_api:
                        print(f"  [SEARCH API] заблокирован антиботом: {first_ret[:60]}")
                    return

        if is_search_api or self.dump_api:
            self._dump_counter += 1
            fname = f"goofish_api_{self._dump_counter}.json"
            with open(fname, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            tag = "[SEARCH API]" if is_search_api else "[API]"
            print(f"  {tag} сохранён → {fname}  ({url[:70]})")

        items = extract_items_from_json(data)
        if items:
            self._intercepted.extend(items)
            self._api_hit = True
            tag = "[SEARCH API]" if is_search_api else "[API]"
            print(f"  {tag} +{len(items)} товаров ← {url[:80]}")
        elif is_search_api:
            print(f"  [SEARCH API] товары НЕ извлечены — проверь файл выше")

    async def run(self) -> list[dict]:
        url = build_search_url(self.keyword, self.category, self.price_min, self.price_max, self.brand)

        print(f"\n{'='*60}\nGoofish Parser\n{'='*60}")
        print(f"URL: {url}")
        if self.keyword:   print(f"Ключевое слово : {self.keyword}")
        if self.brand:     print(f"Бренд          : {self.brand}")
        if self.category:  print(f"Категория      : {self.category}")
        if self.price_min is not None: print(f"Цена от        : ¥{self.price_min}")
        if self.price_max is not None: print(f"Цена до        : ¥{self.price_max}")
        print()

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=False)
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/122.0.0.0 Safari/537.36"
                ),
                locale="zh-CN",
                viewport={"width": 1440, "height": 900},
            )

            if os.path.exists(COOKIES_FILE):
                with open(COOKIES_FILE, encoding="utf-8") as f:
                    cookies = json.load(f)
                await context.add_cookies(cookies)
                print(f"Куки загружены из {COOKIES_FILE}")

            page = await context.new_page()
            page.on("response", self._on_response)

            print("Открываем страницу...")
            try:
                await page.goto(url, wait_until="networkidle", timeout=35000)
            except Exception:
                await page.goto(url, wait_until="domcontentloaded", timeout=35000)

            await page.wait_for_timeout(2000)
            popup_selectors = [
                "[class*='close']",
                "[class*='Close']",
                "[class*='modal'] [aria-label='close']",
                "[class*='popup'] button",
                "[class*='dialog'] button",
                "button[class*='close']",
            ]
            for sel in popup_selectors:
                try:
                    btn = page.locator(sel).first
                    if await btn.is_visible(timeout=1000):
                        await btn.click()
                        print("  Попап закрыт.")
                        await page.wait_for_timeout(1000)
                        break
                except Exception:
                    pass

            if not self.headless and not os.path.exists(COOKIES_FILE):
                print("\n⚠ Войдите в аккаунт в браузере, затем нажмите Enter...")
                input()
                cookies = await context.cookies()
                with open(COOKIES_FILE, "w", encoding="utf-8") as f:
                    json.dump(cookies, f, ensure_ascii=False)
                print(f"Куки сохранены в {COOKIES_FILE}")

            print("Ждём загрузки карточек товаров...")
            cards_loaded = False
            for selector in [
                "a[class*='feeds-item-wrap']",
                "a[href*='/item?id=']",
                "[class*='feeds-list']",
            ]:
                try:
                    await page.wait_for_selector(selector, timeout=15000)
                    count = await page.locator(selector).count()
                    print(f"  Карточки найдены: {count} шт. (селектор: {selector})")
                    cards_loaded = True
                    break
                except Exception:
                    continue

            if not cards_loaded:
                print("⚠ Карточки не найдены за 15 сек, продолжаем...")
                await page.wait_for_timeout(3000)

            print(f"Прокручиваем ({self.scroll_times} раз)...")
            prev_count = 0
            for i in range(self.scroll_times):
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await page.wait_for_timeout(3000)
                count = await page.locator("a[class*='feeds-item-wrap'], a[href*='/item?id=']").count()
                print(f"  Прокрутка {i+1}/{self.scroll_times} — карточек: {count}")
                if count == prev_count and i > 1:
                    print("  Новых нет, завершаем.")
                    break
                prev_count = count

            html = await page.content()
            await browser.close()

        if self.debug:
            with open("goofish_debug.html", "w", encoding="utf-8") as f:
                f.write(html)
            print("\n[DEBUG] HTML сохранён → goofish_debug.html")
            soup = BeautifulSoup(html, "html.parser")
            price_span = soup.find("span", class_=re.compile(r"number--"))
            if price_span:
                node = price_span
                for _ in range(8):
                    if not node.parent:
                        break
                    node = node.parent
                    if node.find("a", href=re.compile(r"[?&]id=\d+")):
                        break
                print(f"\n[DEBUG] HTML карточки товара:\n")
                print(node.prettify()[:4000])
            else:
                print("[DEBUG] span с class*=number-- не найден — товары не отрендерились в HTML")

        print("\nПарсим HTML...")
        html_products = parse_html_items(html)
        print(f"✓ Из HTML: {len(html_products)} товаров")

        api_products = [p for p in self._intercepted if p.get("title") and p.get("price_yuan")]
        if api_products:
            print(f"✓ Из API: {len(api_products)} товаров")

        if api_products:
            products = api_products
        else:
            print("  API пуст — используем HTML (результаты могут быть неточными)")
            products = html_products

        seen, unique = set(), []
        for p in products:
            key = p.get("id") or p.get("item_url")
            if key and key in seen:
                continue
            seen.add(key)
            unique.append(p)

        unique = apply_filters(unique, self.price_min, self.price_max, self.brand, self.keyword)
        print(f"После фильтрации: {len(unique)}\n")
        return unique


def print_results(products: list[dict]):
    if not products:
        print("Товары не найдены.")
        return
    print(f"{'#':<4} {'Цена':>9}  {'Хотят':<8}  {'Продавец':<18}  {'Название'}")
    print("-" * 95)
    for i, p in enumerate(products, 1):
        price  = p.get("price") or "—"
        wants  = (p.get("wants") or "—")[:7]
        seller = (p.get("seller") or "—")[:17]
        title  = (p.get("title") or "—")[:50]
        print(f"{i:<4} {price:>9}  {wants:<8}  {seller:<18}  {title}")
    print(f"\nИтого: {len(products)} товаров")


def save_results(products: list[dict], filename: str):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)
    print(f"Сохранено в: {filename}")


def main():
    ap = argparse.ArgumentParser(
        description="Парсер goofish.com (Xianyu / 闲鱼)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Категории (--category):
""" + "\n".join(f"  {k}  {v}" for k, v in CATEGORY_MAP.items()) + """

Примеры:
  python goofish_parser.py --keyword "кроссовки" --brand "nike" --price_max 500
  python goofish_parser.py --keyword "iphone 15" --price_min 200 --price_max 1000
  python goofish_parser.py --brand "gucci" --category 50006843 --output gucci.json
  python goofish_parser.py --keyword "sony" --category 50008161 --price_max 2000
  python goofish_parser.py --keyword "adidas" --no-headless   # войти в аккаунт
        """,
    )
    ap.add_argument("--keyword",      type=str, default="", help="Ключевое слово")
    ap.add_argument("--brand",        type=str, help="Бренд (например: nike, adidas, gucci)")
    ap.add_argument("--category",     type=str, help="ID категории")
    ap.add_argument("--price_min",    type=int, help="Минимальная цена ¥")
    ap.add_argument("--price_max",    type=int, help="Максимальная цена ¥")
    ap.add_argument("--scroll_times", type=int, default=6, help="Кол-во прокруток (default: 6)")
    ap.add_argument("--output",       type=str, default="results.json", help="JSON файл результатов")
    ap.add_argument("--no-headless",  action="store_true", help="Показывать браузер")
    ap.add_argument("--debug",        action="store_true",
                    help="Сохранить goofish_debug.html и показать HTML первой карточки")
    ap.add_argument("--dump-api",     action="store_true",
                    help="Сохранять сырые JSON-ответы API в goofish_api_N.json (для отладки)")
    args = ap.parse_args()

    parser = GoofishParser(
        keyword      = args.keyword,
        category     = args.category,
        price_min    = args.price_min,
        price_max    = args.price_max,
        brand        = args.brand,
        scroll_times = args.scroll_times,
        headless     = not args.no_headless,
        debug        = args.debug,
        dump_api     = args.dump_api,
    )
    products = asyncio.run(parser.run())
    print_results(products)
    save_results(products, args.output)


if __name__ == "__main__":
    main()