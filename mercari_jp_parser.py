import argparse, asyncio, json, os, re
from typing import Optional
from urllib.parse import urlencode

try:
    from playwright.async_api import async_playwright
except ImportError:
    raise SystemExit("pip install playwright && playwright install chromium")
try:
    from bs4 import BeautifulSoup
except ImportError:
    raise SystemExit("pip install beautifulsoup4")

BASE_URL = "https://jp.mercari.com"
COOKIES_FILE = "mercari_jp_cookies.json"

CATEGORY_MAP = {
    "1":  "レディース (Женская одежда)",
    "2":  "メンズ (Мужская одежда)",
    "3":  "ベビー・キッズ (Дети)",
    "4":  "インテリア・住まい・小物 (Дом)",
    "5":  "ハンドメイド (Хэндмейд)",
    "6":  "エンタメ・ホビー (Развлечения)",
    "7":  "おもちゃ・ゲーム (Игрушки/Игры)",
    "8":  "スポーツ・レジャー (Спорт)",
    "9":  "チケット (Билеты)",
    "10": "本・音楽・ゲーム (Книги/Музыка)",
    "11": "アンティーク・コレクション (Антиквариат)",
    "12": "食品・飲料・酒 (Еда/Напитки)",
    "13": "コスメ・香水・美容 (Косметика)",
    "14": "家電・スマホ・カメラ (Электроника)",
    "15": "自動車・オートバイ (Авто/Мото)",
    "17": "その他 (Прочее)",
}

CONDITION_MAP = {
    "new": "1", "like_new": "2", "good": "3", "fair": "4", "poor": "5",
}

def build_search_url(keyword, brand, category, price_min, price_max, condition, status="on_sale"):
    params = {}
    q = " ".join(p for p in [brand, keyword] if p)
    if q:
        params["keyword"] = q
    if category:
        params["category_id"] = category
    if price_min is not None:
        params["price_min"] = price_min
    if price_max is not None:
        params["price_max"] = price_max
    if condition and condition in CONDITION_MAP:
        params["item_condition_id"] = CONDITION_MAP[condition]
    if status == "sold":
        params["status"] = "sold_out"
    return f"{BASE_URL}/search?" + urlencode(params)

def parse_price(text):
    if not text:
        return None
    clean = re.sub(r"[^\d.]", "", str(text))
    try:
        return float(clean)
    except ValueError:
        return None

def normalize_api_item(item):
    try:
        item_id = str(item.get("id") or "")
        name = item.get("name") or item.get("title") or ""
        if not item_id.startswith("m") or len(item_id) < 5:
            return None
        if not name or len(name) < 2:
            return None
        raw_price = item.get("price") or item.get("sellPrice") or 0
        if isinstance(raw_price, int) and raw_price < 10000000:
            price_val = float(raw_price)
        elif isinstance(raw_price, str):
            price_val = parse_price(raw_price) or 0.0
        else:
            price_val = float(raw_price or 0)
        if price_val <= 0:
            return None
        img = ""
        thumbnails = item.get("thumbnails") or []
        if thumbnails and isinstance(thumbnails[0], str):
            img = thumbnails[0]
        if not img:
            photos = item.get("photos") or []
            if photos:
                first = photos[0]
                if isinstance(first, dict):
                    img = first.get("uri") or first.get("url") or first.get("thumbnail") or ""
                elif isinstance(first, str):
                    img = first
        if not img:
            img = item.get("thumbnailUrl") or item.get("imageUrl") or ""
        seller_data = item.get("seller") or item.get("sellerInfo") or {}
        seller = (seller_data.get("name") or seller_data.get("nickname") or "") if isinstance(seller_data, dict) else ""
        brand_data = item.get("brand") or {}
        brand = (brand_data.get("name") or "") if isinstance(brand_data, dict) else str(brand_data)
        cond_data = item.get("itemCondition") or item.get("condition") or {}
        condition = (cond_data.get("name") or cond_data.get("label") or "") if isinstance(cond_data, dict) else str(cond_data)
        status = item.get("status") or item.get("itemStatus") or ""
        return {
            "id": item_id, "name": name, "brand": brand, "condition": condition,
            "seller": seller, "price_jpy": int(price_val),
            "price": f"¥{int(price_val):,}", "status": status,
            "image_url": img if isinstance(img, str) else "",
            "item_url": f"{BASE_URL}/item/{item_id}",
        }
    except Exception:
        return None

def extract_items_from_json(data, depth=0):
    if depth > 7:
        return []
    if isinstance(data, list):
        results = []
        for el in data:
            if isinstance(el, dict):
                norm = normalize_api_item(el)
                if norm:
                    results.append(norm)
                else:
                    results.extend(extract_items_from_json(el, depth + 1))
        return results
    if isinstance(data, dict):
        for key in ["items", "itemsList", "data", "result", "results", "searchResult", "hits", "list", "nodes"]:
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

def parse_html_items(html):
    soup = BeautifulSoup(html, "html.parser")
    results = []
    seen = set()
    cards = soup.find_all(lambda t: t.name in ("li", "a", "div") and
                          t.get("data-testid", "").startswith("item"))
    if not cards:
        cards = soup.find_all("a", href=re.compile(r"/item/m\d+"))
    for card in cards:
        if card.name == "a" and re.search(r"/item/m\d+", card.get("href", "")):
            link = card
        else:
            link = card.find("a", href=re.compile(r"/item/m\d+"))
        if not link:
            continue
        href = link.get("href", "")
        m = re.search(r"/item/(m\d+)", href)
        if not m:
            continue
        item_id = m.group(1)
        if item_id in seen:
            continue
        seen.add(item_id)
        item_url = (BASE_URL + href if href.startswith("/") else href if href.startswith("http") else f"{BASE_URL}/item/{item_id}")
        name = ""
        name_tag = card.find(attrs={"data-testid": re.compile(r"name|title", re.I)})
        if name_tag:
            name = name_tag.get_text(strip=True)
        if not name:
            name = link.get("aria-label", "").strip()
        if not name:
            candidates = [t.get_text(strip=True) for t in card.find_all(["p", "span"])
                          if len(t.get_text(strip=True)) > 3 and "¥" not in t.get_text()
                          and not t.get_text(strip=True).replace(",", "").isdigit()]
            name = max(candidates, key=len) if candidates else ""
        price_val = None
        price_tag = card.find(attrs={"data-testid": re.compile(r"price", re.I)})
        if price_tag:
            price_val = parse_price(price_tag.get_text(strip=True))
        if not price_val:
            for tag in card.find_all(["p", "span", "div"]):
                txt = tag.get_text(strip=True)
                if "¥" in txt or re.match(r"^\d[\d,]+$", txt):
                    price_val = parse_price(txt)
                    if price_val:
                        break
        img_tag = card.find("img")
        img_src = ""
        if img_tag:
            src = img_tag.get("src") or img_tag.get("data-src") or ""
            if src and not src.startswith("data:"):
                img_src = ("https:" + src) if src.startswith("//") else src
        if not name and not item_id:
            continue
        results.append({
            "id": item_id, "name": name, "brand": "", "condition": "", "seller": "",
            "price_jpy": int(price_val) if price_val else None,
            "price": f"¥{int(price_val):,}" if price_val else "",
            "status": "", "image_url": img_src, "item_url": item_url,
        })
    return results

def apply_filters(products, price_min, price_max, brand=None):
    result = []
    brand_lower = brand.lower() if brand else None
    for p in products:
        price = p.get("price_jpy")
        if price is not None:
            if price_min is not None and price < price_min:
                continue
            if price_max is not None and price > price_max:
                continue
        if brand_lower:
            if brand_lower not in (p.get("brand") or "").lower() and brand_lower not in (p.get("name") or "").lower():
                continue
        result.append(p)
    return result

class MercariJPParser:
    def __init__(self, keyword="", brand=None, category=None, price_min=None, price_max=None,
                 condition=None, status="on_sale", scroll_times=5, headless=True, debug=False):
        self.keyword = keyword
        self.brand = brand
        self.category = category
        self.price_min = price_min
        self.price_max = price_max
        self.condition = condition
        self.status = status
        self.scroll_times = scroll_times
        self.headless = headless
        self.debug = debug
        self._intercepted = []
        self._dump_counter = 0

    async def _on_response(self, response):
        url = response.url
        is_search = any(kw in url for kw in ["/v1/api", "/api/", "search", "item_list", "itemsList", "jp.mercari.com/api"])
        if not is_search or response.status != 200:
            return
        ct = response.headers.get("content-type", "")
        if not any(t in ct for t in ["json", "javascript", "text"]):
            return
        try:
            text = await response.text()
            if not (text.strip().startswith("{") or text.strip().startswith("[")):
                return
            data = json.loads(text)
        except Exception:
            return
        if self.debug:
            self._dump_counter += 1
            fname = f"mercari_jp_api_{self._dump_counter}.json"
            with open(fname, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"  [API] сохранён → {fname}  ({url[:70]})")
        items = extract_items_from_json(data)
        if items:
            self._intercepted.extend(items)
            print(f"  [API] +{len(items)} товаров ← {url[:80]}")

    async def run(self):
        url = build_search_url(self.keyword, self.brand, self.category,
                               self.price_min, self.price_max, self.condition, self.status)
        print(f"\n{'='*60}\nMercari JP Parser\n{'='*60}")
        print(f"URL: {url}")
        if self.keyword:   print(f"Ключевое слово : {self.keyword}")
        if self.brand:     print(f"Бренд          : {self.brand}")
        if self.category:  print(f"Категория      : {self.category} ({CATEGORY_MAP.get(self.category, '?')})")
        if self.price_min: print(f"Цена от        : ¥{self.price_min:,}")
        if self.price_max: print(f"Цена до        : ¥{self.price_max:,}")
        print()
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                locale="ja-JP", viewport={"width": 1440, "height": 900},
            )
            if os.path.exists(COOKIES_FILE):
                with open(COOKIES_FILE, encoding="utf-8") as f:
                    await context.add_cookies(json.load(f))
                print(f"Куки загружены из {COOKIES_FILE}")
            page = await context.new_page()
            page.on("response", self._on_response)
            print("Открываем страницу...")
            try:
                await page.goto(url, wait_until="networkidle", timeout=35000)
            except Exception:
                await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            await page.wait_for_timeout(2000)
            for sel in ["button[aria-label='閉じる']", "[class*='close']", "button:has-text('同意する')", "button:has-text('OK')"]:
                try:
                    btn = page.locator(sel).first
                    if await btn.is_visible(timeout=1000):
                        await btn.click()
                        await page.wait_for_timeout(500)
                        break
                except Exception:
                    pass
            print("Ждём загрузки карточек...")
            cards_loaded = False
            for selector in ["[data-testid='item-cell']", "a[href*='/item/m']", "li[data-testid]", "[class*='ItemCell']"]:
                try:
                    await page.wait_for_selector(selector, timeout=15000)
                    count = await page.locator(selector).count()
                    print(f"  Карточки найдены: {count} шт.")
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
                await page.wait_for_timeout(2500)
                count = await page.locator("a[href*='/item/m']").count()
                print(f"  Прокрутка {i+1}/{self.scroll_times} — карточек: {count}")
                if count == prev_count and i > 1:
                    print("  Новых нет, завершаем.")
                    break
                prev_count = count
            html = await page.content()
            await browser.close()
        if self.debug:
            with open("mercari_jp_debug.html", "w", encoding="utf-8") as f:
                f.write(html)
            print("\n[DEBUG] HTML сохранён → mercari_jp_debug.html")
            soup = BeautifulSoup(html, "html.parser")
            card = (soup.find(lambda t: t.get("data-testid", "").startswith("item")) or
                    soup.find("a", href=re.compile(r"/item/m\d+")))
            if card:
                node = card
                for _ in range(4):
                    if node.parent: node = node.parent
                print("\n[DEBUG] HTML карточки:\n")
                print(node.prettify()[:4000])
            else:
                print("[DEBUG] Карточки не найдены в HTML")
        print("\nПарсим HTML...")
        html_products = parse_html_items(html)
        print(f"✓ Из HTML: {len(html_products)} товаров")
        api_products = [p for p in self._intercepted if p.get("name")]
        if api_products:
            print(f"✓ Из API: {len(api_products)} товаров")
        api_ids = {p["id"] for p in api_products}
        products = api_products.copy()
        for p in html_products:
            if p["id"] not in api_ids:
                products.append(p)
        seen, unique = set(), []
        for p in products:
            key = p.get("id") or p.get("item_url")
            if key and key in seen: continue
            seen.add(key)
            unique.append(p)
        unique = apply_filters(unique, self.price_min, self.price_max, self.brand)
        print(f"После фильтрации: {len(unique)}\n")
        return unique

def print_results(products):
    if not products:
        print("Товары не найдены.")
        return
    print(f"{'#':<4} {'Цена':>10}  {'Состояние':<10}  {'Бренд':<12}  {'Продавец':<14}  {'Название'}")
    print("-" * 100)
    for i, p in enumerate(products, 1):
        price = p.get("price") or "—"
        condition = (p.get("condition") or "—")[:9]
        brand = (p.get("brand") or "—")[:11]
        seller = (p.get("seller") or "—")[:13]
        name = (p.get("name") or "—")[:45]
        status = " [SOLD]" if "sold" in (p.get("status") or "").lower() else ""
        print(f"{i:<4} {price:>10}  {condition:<10}  {brand:<12}  {seller:<14}  {name}{status}")
    print(f"\nИтого: {len(products)} товаров")

def save_results(products, filename):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)
    print(f"Сохранено в: {filename}")

def main():
    ap = argparse.ArgumentParser(
        description="Парсер jp.mercari.com (Mercari Japan)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Категории (--category):
""" + "\n".join(f"  {k:<4}  {v}" for k, v in CATEGORY_MAP.items()) + """

Состояния (--condition): new, like_new, good, fair, poor

Примеры:
  python mercari_jp_parser.py --keyword "nike"
  python mercari_jp_parser.py --keyword "iphone 13" --condition like_new --price_max 50000
  python mercari_jp_parser.py --brand "gucci" --category 1 --price_max 100000
  python mercari_jp_parser.py --keyword "sony" --output sony.json --scroll_times 10
  python mercari_jp_parser.py --keyword "adidas" --debug
        """
    )
    ap.add_argument("--keyword",      type=str, default="")
    ap.add_argument("--brand",        type=str)
    ap.add_argument("--category",     type=str)
    ap.add_argument("--price_min",    type=int)
    ap.add_argument("--price_max",    type=int)
    ap.add_argument("--condition",    type=str, choices=["new", "like_new", "good", "fair", "poor"])
    ap.add_argument("--status",       type=str, default="on_sale", choices=["on_sale", "sold", "all"])
    ap.add_argument("--scroll_times", type=int, default=5)
    ap.add_argument("--output",       type=str, default="results.json")
    ap.add_argument("--no-headless",  action="store_true")
    ap.add_argument("--debug",        action="store_true")
    args = ap.parse_args()

    parser = MercariJPParser(
        keyword=args.keyword, brand=args.brand, category=args.category,
        price_min=args.price_min, price_max=args.price_max, condition=args.condition,
        status=args.status, scroll_times=args.scroll_times,
        headless=not args.no_headless, debug=args.debug,
    )
    products = asyncio.run(parser.run())
    print_results(products)
    save_results(products, args.output)

if __name__ == "__main__":
    main()