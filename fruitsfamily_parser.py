import argparse
import asyncio
import json
import re
from typing import Optional
from urllib.parse import quote, unquote

try:
    from playwright.async_api import async_playwright
except ImportError:
    raise SystemExit("Установите: pip install playwright && playwright install chromium")

try:
    from bs4 import BeautifulSoup, Tag
except ImportError:
    raise SystemExit("Установите: pip install beautifulsoup4")


BASE_URL = "https://fruitsfamily.com"

CATEGORY_MAP = {
    "outer": "아우터", "tops": "상의", "bottoms": "하의",
    "shoes": "신발", "bags": "가방", "accessories": "악세서리",
    "goods": "잡화", "sports": "스포츠", "kids": "키즈",
}


def build_url(keyword, category):
    base = f"{BASE_URL}/search/{quote(keyword)}" if keyword else f"{BASE_URL}/discover"
    params = ["sort=POPULAR"]
    if category:
        params.append(f"subcategoryIds={category}")
    return base + "?" + "&".join(params)


def parse_price(text):
    digits = re.sub(r"[^0-9]", "", text)
    return int(digits) if digits else None


def slug_to_title(slug: str) -> str:
    decoded = unquote(slug)
    return decoded.replace("-", " ").strip()


def find_product_container(link_tag: Tag) -> Tag:
    node = link_tag
    for _ in range(6):
        parent = node.parent
        if parent is None:
            break
        text = parent.get_text()
        if "원" in text:
            return parent
        node = parent
    return link_tag


def parse_container(container: Tag, href: str) -> Optional[dict]:
    try:
        product_url = BASE_URL + href if href.startswith("/") else href
        m = re.search(r"/product/([^/?#]+)(?:/([^?#]+))?", href)
        product_id = m.group(1) if m else ""
        slug       = m.group(2) if m and m.group(2) else ""

        image_url = ""
        for img in container.find_all("img"):
            src = img.get("src", "")
            if src and not src.startswith("data:"):
                image_url = src
                break

        brand = ""
        brand_tag = container.find("a", href=re.compile(r"/brand/"))
        if brand_tag:
            brand = brand_tag.get_text(strip=True)

        for img in container.find_all("img"):
            img.decompose()
        texts = [t.strip() for t in container.stripped_strings if t.strip()]

        if brand and brand in texts:
            texts.remove(brand)
            
        price_text = next((t for t in texts if "원" in t), "")
        price_int  = parse_price(price_text) if price_text else None

        condition = "새상품" if any("새상품" in t for t in texts) else ""

        discount = next((t for t in texts if re.fullmatch(r"\d+%", t.strip())), "")

        skip_set = {price_text, condition, discount, brand}
        size = next(
            (t for t in texts
             if t not in skip_set and "원" not in t and "%" not in t and len(t) <= 6),
            ""
        )

        title = next(
            (t for t in sorted(texts, key=len, reverse=True)
             if t not in skip_set and t != size and "원" not in t
             and "%" not in t and len(t) > 3),
            slug_to_title(slug) if slug else ""
        )

        likes = 0
        for t in reversed(texts):
            if t.isdigit() and len(t) <= 6:
                likes = int(t)
                break

        return {
            "id":          product_id,
            "title":       title,
            "brand":       brand,
            "size":        size,
            "condition":   condition,
            "discount":    discount,
            "price_int":   price_int,
            "price":       price_text,
            "likes":       likes,
            "image_url":   image_url,
            "product_url": product_url,
        }
    except Exception as e:
        return None


def parse_page(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")

    product_links = soup.find_all("a", href=re.compile(r"/product/[^/?#]+"))

    products = []
    seen_ids = set()

    for link in product_links:
        href = link.get("href", "")

        if link.find_parent("a", href=re.compile(r"/product/")):
            continue

        container = find_product_container(link)

        p = parse_container(container, href)
        if not p:
            continue

        key = p["id"] or p["product_url"]
        if key in seen_ids:
            continue
        seen_ids.add(key)

        products.append(p)

    return products


def apply_filters(products, brand, price_min, price_max):
    result = []
    for p in products:
        if brand and brand.lower() not in (p.get("brand") or "").lower():
            continue
        price = p.get("price_int")
        if price is not None:
            if price_min and price < price_min:
                continue
            if price_max and price > price_max:
                continue
        result.append(p)
    return result


class FruitsFamilyParser:
    def __init__(self, keyword=None, category=None, brand=None,
                 price_min=None, price_max=None,
                 scroll_times=8, headless=True, debug=False):
        self.keyword      = keyword
        self.category     = category
        self.brand        = brand
        self.price_min    = price_min
        self.price_max    = price_max
        self.scroll_times = scroll_times
        self.headless     = headless
        self.debug        = debug

    async def run(self) -> list[dict]:
        url = build_url(self.keyword, self.category)

        print(f"\n{'='*60}\nFruitsFamily Parser\n{'='*60}")
        print(f"URL: {url}")
        if self.keyword:   print(f"Ключевое слово : {self.keyword}")
        if self.category:  print(f"Категория      : {self.category}")
        if self.brand:     print(f"Бренд          : {self.brand}")
        if self.price_min: print(f"Цена от        : {self.price_min:,}₩")
        if self.price_max: print(f"Цена до        : {self.price_max:,}₩")
        print()

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/121.0.0.0 Safari/537.36"
                ),
                locale="ko-KR",
                viewport={"width": 1280, "height": 900},
            )
            page = await context.new_page()

            print("Открываем страницу...")
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)

            try:
                await page.wait_for_selector("a[href*='/product/']", timeout=15000)
                print("Карточки товаров найдены.")
            except Exception:
                print("⚠ Карточки не найдены.")

            print(f"Прокручиваем ({self.scroll_times} раз)...")
            prev_count = 0
            for i in range(self.scroll_times):
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await page.wait_for_timeout(1500)
                count = await page.locator("a[href*='/product/']").count()
                print(f"  Прокрутка {i+1}/{self.scroll_times} — карточек: {count}")
                if count == prev_count and i > 1:
                    print("  Новых товаров нет, заканчиваем.")
                    break
                prev_count = count

            html = await page.content()
            await browser.close()

        if self.debug:
            debug_file = "debug_page.html"
            with open(debug_file, "w", encoding="utf-8") as f:
                f.write(html)
            print(f"\n[DEBUG] HTML сохранён в {debug_file}")
            soup = BeautifulSoup(html, "html.parser")
            first_link = soup.find("a", href=re.compile(r"/product/[^/?#]+"))
            if first_link:
                container = find_product_container(first_link)
                print(f"\n[DEBUG] HTML контейнера первой карточки:\n")
                print(container.prettify()[:3000])

        print("\nПарсим HTML...")
        products = parse_page(html)
        print(f"Найдено: {len(products)}")

        products = apply_filters(products, self.brand, self.price_min, self.price_max)
        print(f"После фильтрации: {len(products)}\n")
        return products


def print_results(products):
    if not products:
        print("Товары не найдены.")
        return
    print(f"{'#':<4} {'Бренд':<22} {'Цена':>13}  {'Р':>5}  {'Название'}")
    print("-" * 90)
    for i, p in enumerate(products, 1):
        brand = (p.get("brand") or "—")[:21]
        title = (p.get("title") or "—")[:45]
        price = p.get("price") or "—"
        size  = (p.get("size") or "—")[:5]
        extra = ""
        if p.get("condition"):
            extra += " [new]"
        if p.get("discount"):
            extra += f" {p['discount']}"
        print(f"{i:<4} {brand:<22} {price:>13}  {size:>5}  {title}{extra}")
    print(f"\nИтого: {len(products)} товаров")


def save_results(products, filename):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)
    print(f"Сохранено в: {filename}")


def main():
    ap = argparse.ArgumentParser(description="Парсер fruitsfamily.com")
    ap.add_argument("--keyword",      type=str)
    ap.add_argument("--category",     type=str, help=f"Категории: {', '.join(CATEGORY_MAP)}")
    ap.add_argument("--brand",        type=str)
    ap.add_argument("--price_min",    type=int)
    ap.add_argument("--price_max",    type=int)
    ap.add_argument("--scroll_times", type=int, default=8)
    ap.add_argument("--output",       type=str, default="results.json")
    ap.add_argument("--no-headless",  action="store_true", help="Показывать браузер")
    ap.add_argument("--debug",        action="store_true",
                    help="Сохранить debug_page.html и показать HTML первой карточки")
    args = ap.parse_args()

    parser = FruitsFamilyParser(
        keyword=args.keyword, category=args.category,
        brand=args.brand, price_min=args.price_min, price_max=args.price_max,
        scroll_times=args.scroll_times, headless=not args.no_headless,
        debug=args.debug,
    )
    products = asyncio.run(parser.run())
    print_results(products)
    save_results(products, args.output)


if __name__ == "__main__":
    main()