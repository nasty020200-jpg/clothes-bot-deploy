import asyncio
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

BASE_URL  = "https://www.goofish.com"
MAX_PAGES = 2

SEL_SEARCH_INPUT  = "input.search-input--WY2l9QD3"
SEL_SEARCH_BUTTON = "button.search-icon--bewLHteU"
SEL_CARD          = "a.feeds-item-wrap--rGdH_KoF"
SEL_IMAGE         = "img.feeds-image--TDRC4fV1"
SEL_TITLE_DIV     = "div.row1-wrap-title--qIlOySTh"
SEL_TITLE_SPAN    = "span.main-title--sMrtWSJa"
SEL_PRICE         = "span.number--NKh1vXWM"
SEL_CLOSE_BG      = "div.closeIconBg--cubvOqVh"
SEL_CLOSE_ICON    = "img.closeIcon--gwB7wNKs"

CATEGORY_RU: dict[str, str] = {
    "50008161": "Телефоны / Электроника",
    "50010867": "Компьютеры",
    "50006843": "Одежда / Обувь / Сумки",
    "50013895": "Косметика",
    "50018814": "Спорт / Туризм",
    "50008735": "Книги / Игры",
    "50022520": "Дом / Техника",
    "50014815": "Дети",
    "50021840": "Игрушки",
    "50024034": "Авто",
}

_executor = ThreadPoolExecutor(max_workers=1)


def search_goofish_categories(query: str) -> list[tuple[str, str]]:
    q = query.lower()
    results = [(k, v) for k, v in CATEGORY_RU.items() if q in v.lower()]
    return results or list(CATEGORY_RU.items())


def _create_driver():
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    opts = Options()
    opts.add_argument("--headless=new") 
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
    opts.add_experimental_option("useAutomationExtension", False)
    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    driver = webdriver.Chrome(options=opts)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    return driver


def _try_click(driver, sel: str) -> bool:
    try:
        el = driver.find_element("css selector", sel)
        driver.execute_script("arguments[0].scrollIntoView(true);", el)
        time.sleep(0.3)
        driver.execute_script("arguments[0].click();", el)
        return True
    except Exception:
        return False


def _close_popup(driver):
    for attempt in range(2):
        time.sleep(2)
        closed = _try_click(driver, SEL_CLOSE_BG) or _try_click(driver, SEL_CLOSE_ICON)
        if closed:
            logger.info(f"[Goofish] Попап закрыт (попытка {attempt + 1})")
        else:
            try:
                result = driver.execute_script(f"""
                    var el = document.querySelector('{SEL_CLOSE_BG}')
                           || document.querySelector('{SEL_CLOSE_ICON}');
                    if (el && el.offsetParent !== null) {{ el.click(); return true; }}
                    return false;
                """)
                if result:
                    logger.info(f"[Goofish] Попап закрыт JS (попытка {attempt + 1})")
                else:
                    logger.info(f"[Goofish] Попап не найден (попытка {attempt + 1})")
            except Exception:
                pass
        time.sleep(1)


def _fix_image_url(src: str) -> str:
    if not src:
        return ""
    if src.startswith("//"):
        src = "https:" + src
    if not src.startswith("http"):
        return ""
    src = re.sub(r"_\.webp$", "", src)
    src = re.sub(r"\.webp$", "", src)
    src = src.replace(".jpg.jpg", ".jpg")
    return src


def _parse_items(driver) -> list[dict]:
    cards = driver.find_elements("css selector", SEL_CARD)
    for card in cards:
        try:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", card)
            time.sleep(0.08)
        except Exception:
            pass
    time.sleep(2)

    cards = driver.find_elements("css selector", SEL_CARD)
    logger.info(f"[Goofish] Карточек на странице: {len(cards)}")

    products = []
    seen_ids: set = set()

    for card in cards:
        try:
            link = card.get_attribute("href") or ""
            if not link:
                continue

            product_id = None
            if "id=" in link:
                product_id = link.split("id=")[1].split("&")[0]
            if not product_id or product_id in seen_ids:
                continue
            seen_ids.add(product_id)

            title = ""
            try:
                title_div = card.find_element("css selector", SEL_TITLE_DIV)
                title = title_div.get_attribute("title") or ""
            except Exception:
                pass
            if not title:
                try:
                    title = card.find_element("css selector", SEL_TITLE_SPAN).text.strip()
                except Exception:
                    pass

            price = ""
            try:
                price = card.find_element("css selector", SEL_PRICE).text.strip()
            except Exception:
                pass

            image_url = ""
            try:
                img = card.find_element("css selector", SEL_IMAGE)
                for attr in ["src", "data-src", "data-lazy-src"]:
                    src = img.get_attribute(attr) or ""
                    if src and "data:image" not in src and len(src) > 20:
                        image_url = _fix_image_url(src)
                        break
            except Exception:
                pass

            if not title or not price:
                continue

            products.append({
                "title":     title[:300],
                "price":     f"¥{price}",
                "price_int": int(re.sub(r"[^\d]", "", price)) if price else None,
                "brand":     "",
                "url":       link if link.startswith("http") else f"{BASE_URL}{link}",
                "image_url": image_url,
            })

        except Exception as e:
            logger.debug(f"[Goofish] Ошибка карточки: {e}")

    return products


def _sync_search_goofish(keyword, category, brand, price_min, price_max) -> list[dict]:
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    driver = _create_driver()

    try:
        driver.get(BASE_URL)
        logger.info("[Goofish] Страница открыта")
        time.sleep(5)

        _close_popup(driver)

        try:
            search_box = WebDriverWait(driver, 8).until(
                lambda d: d.find_element("css selector", SEL_SEARCH_INPUT)
            )
            logger.info("[Goofish] Поле поиска найдено")
        except Exception:
            logger.error("[Goofish] Поле поиска не найдено")
            return []

        q_parts = [p for p in [brand, keyword] if p]
        query = " ".join(q_parts)
        logger.info(f"[Goofish] Запрос: {query}")

        search_box.click()
        time.sleep(0.3)
        search_box.clear()
        time.sleep(0.2)
        for char in query:
            search_box.send_keys(char)
            time.sleep(0.05)
        time.sleep(0.5)

        if not _try_click(driver, SEL_SEARCH_BUTTON):
            search_box.send_keys(Keys.ENTER)
            logger.info("[Goofish] Нажат Enter")
        else:
            logger.info("[Goofish] Нажата кнопка поиска")

        time.sleep(5)

        _close_popup(driver)

        try:
            WebDriverWait(driver, 20).until(
                lambda d: len(d.find_elements("css selector", SEL_CARD)) > 0
            )
            logger.info("[Goofish] Товары загружены")
        except Exception:
            logger.error("[Goofish] Товары не загрузились за 20 сек")
            return []

        if price_min or price_max:
            try:
                time.sleep(2)
                price_inputs = driver.find_elements("css selector", "input.search-price-input--p1NQEAuz")
                if len(price_inputs) >= 2:
                    if price_min:
                        price_inputs[0].click()
                        time.sleep(0.3)
                        price_inputs[0].clear()
                        price_inputs[0].send_keys(str(price_min))
                        time.sleep(0.5)
                    if price_max:
                        price_inputs[1].click()
                        time.sleep(0.3)
                        price_inputs[1].clear()
                        price_inputs[1].send_keys(str(price_max))
                        time.sleep(0.3)
                    try:
                        confirm = driver.find_element("css selector", "button.search-price-confirm-button--I2ThavjG")
                        driver.execute_script("arguments[0].click();", confirm)
                        logger.info("[Goofish] Фильтр цен применён (кнопка)")
                    except Exception:
                        price_inputs[1].send_keys(Keys.ENTER)
                        logger.info("[Goofish] Фильтр цен применён (Enter)")
                    time.sleep(4)
            except Exception as e:
                logger.warning(f"[Goofish] Ошибка фильтра цен: {e}")

        for _ in range(5):
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1.5)
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight / 2);")
            time.sleep(1)
        driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(3)

        all_products = []
        seen_urls: set = set()

        for page in range(MAX_PAGES):
            logger.info(f"[Goofish] Парсим страницу {page + 1}/{MAX_PAGES}")

            if page > 0:
                time.sleep(2)
                for _ in range(3):
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(1)
                driver.execute_script("window.scrollTo(0, 0);")
                time.sleep(2)

            page_products = _parse_items(driver)
            new = [p for p in page_products if p["url"] not in seen_urls]
            for p in new:
                seen_urls.add(p["url"])
            all_products.extend(new)
            logger.info(f"[Goofish] +{len(new)} товаров")

            if page < MAX_PAGES - 1:
                try:
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(2)
                    next_btn = driver.find_element(
                        "css selector", "[class*='pagination-arrow-right']"
                    )
                    parent = next_btn.find_element("xpath", "..")
                    if parent.get_attribute("disabled"):
                        logger.info("[Goofish] Последняя страница")
                        break
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", parent)
                    time.sleep(1)
                    driver.execute_script("arguments[0].click();", parent)
                    logger.info(f"[Goofish] Переход на стр. {page + 2}")
                    time.sleep(4)
                except Exception:
                    break

        logger.info(f"[Goofish] Итого: {len(all_products)} товаров")
        return all_products

    finally:
        driver.quit()


async def search_goofish(
    keyword: str | None = None,
    category: str | None = None,
    brand: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
) -> list[dict]:
    if not keyword and not brand and not category:
        raise ValueError("Укажи хотя бы ключевое слово, бренд или категорию.")

    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        _executor,
        _sync_search_goofish,
        keyword, category, brand, price_min, price_max,
    )