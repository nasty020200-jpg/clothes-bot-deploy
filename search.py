import asyncio
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from service import save_preset
from inline import (
    back_to_filters_kb,
    categories_kb,
    filters_kb,
    price_filter_kb,
    shop_select_kb,
)
from __init__ import SHOP_NAMES, get_categories_for_shop, run_search
from states import SearchStates

router = Router()

_results_cache: dict[int, list[dict]] = {}

BATCH_SIZE = 10

def _format_filters(data: dict) -> str:
    lines = []
    if data.get("shop"):
        lines.append(f"- <i>Магазин: {SHOP_NAMES.get(data['shop'], data['shop'])}</i>")
    if data.get("keyword"):
        lines.append(f"- <i>Ключевое слово: {data['keyword']}</i>")
    if data.get("category"):
        lines.append(f"- <i>Категория: {data['category']}</i>")
    if data.get("brand"):
        lines.append(f"- <i>Бренд: {data['brand']}</i>")
    if data.get("price_min") or data.get("price_max"):
        pmin = data.get("price_min", "—")
        pmax = data.get("price_max", "—")
        lines.append(f"- <i>Цена: от {pmin} до {pmax}</i>")
    return "\n".join(lines) if lines else "<i>Фильтры не заданы</i>"


async def show_filter_settings(target: Message | CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    filters_text = _format_filters(data)
    shop = data.get("shop")

    text = (
        "⚙️ <b>Настройки поиска</b>\n\n"
        f"{filters_text}\n\n"
        "Добавь фильтры или нажми <b>Сбросить</b>"
    )

    await state.set_state(SearchStates.setting_filters)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=filters_kb(shop=shop))
    else:
        try:
            await target.message.edit_text(text, reply_markup=filters_kb(shop=shop))
        except Exception:
            await target.message.answer(text, reply_markup=filters_kb(shop=shop))
        await target.answer()


def _more_kb(offset: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📦 Скинуть ещё", callback_data=f"results:more:{offset}")],
        [
            InlineKeyboardButton(text="🔄Новый поиск", callback_data="action:search"),
            InlineKeyboardButton(text="🏠Главная", callback_data="action:home"),
        ],
    ])


def _end_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔄Новый поиск", callback_data="action:search"),
            InlineKeyboardButton(text="🏠Главная", callback_data="action:home"),
        ],
    ])


async def send_results_batch(
    message: Message,
    results: list[dict],
    offset: int,
) -> None:
    from aiogram.types import BufferedInputFile

    total = len(results)
    batch = results[offset:offset + BATCH_SIZE]
    next_offset = offset + len(batch)
    has_more = next_offset < total

    for i, item in enumerate(batch):
        is_last = (i == len(batch) - 1)

        title = item.get("title", "Без названия")
        price = item.get("price", "—")
        url = item.get("url", "")
        image_url = item.get("image_url", "")

        safe_title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        link_part = f'\n<a href="{url}">Открыть товар</a>' if url else ""
        caption = f"<b>{safe_title}</b>\n{price}{link_part}"

        kb = None
        if is_last:
            kb = _more_kb(next_offset) if has_more else _end_kb()

        sent = False

        if image_url:
            try:
                await message.answer_photo(
                    photo=image_url,
                    caption=caption,
                    reply_markup=kb,
                    parse_mode="HTML",
                )
                sent = True
            except Exception:
                pass
            
            if not sent:
                try:
                    import httpx
                    async with httpx.AsyncClient(
                        timeout=10,
                        headers={
                            "Referer": "https://jp.mercari.com/",
                            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        },
                        follow_redirects=True,
                    ) as client:
                        r = await client.get(image_url)
                        if r.status_code == 200 and len(r.content) > 1000:
                            photo = BufferedInputFile(r.content, filename="photo.jpg")
                            await message.answer_photo(
                                photo=photo,
                                caption=caption,
                                reply_markup=kb,
                                parse_mode="HTML",
                            )
                            sent = True
                except Exception:
                    pass

        if not sent:
            try:
                await message.answer(
                    caption,
                    reply_markup=kb,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
            except Exception:
                pass

        if not is_last:
            await asyncio.sleep(0.3)

async def start_search_flow(target: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(SearchStates.choosing_shop)

    if isinstance(target, Message):
        await target.answer("Выбери магазин", reply_markup=shop_select_kb())
    else:
        await target.message.answer("Выбери магазин", reply_markup=shop_select_kb())
        await target.answer()


@router.message(F.text == "🔍Поиск")
async def btn_search(message: Message, state: FSMContext) -> None:
    await start_search_flow(message, state)


@router.callback_query(F.data == "action:search")
async def cb_search(callback: CallbackQuery, state: FSMContext) -> None:
    await start_search_flow(callback, state)

@router.callback_query(F.data.startswith("shop:"), SearchStates.choosing_shop)
async def cb_shop_selected(callback: CallbackQuery, state: FSMContext) -> None:
    shop = callback.data.split(":")[1]
    await state.update_data(shop=shop)
    await callback.answer(f"Выбран {SHOP_NAMES.get(shop, shop)}")
    await show_filter_settings(callback, state)


@router.callback_query(F.data == "filter:back")
async def cb_filter_back(callback: CallbackQuery, state: FSMContext) -> None:
    await show_filter_settings(callback, state)


@router.callback_query(F.data == "filter:reset")
async def cb_filter_reset(callback: CallbackQuery, state: FSMContext) -> None:
    shop = (await state.get_data()).get("shop")
    await state.set_data({"shop": shop})
    await callback.answer("🗑 Фильтры сброшены!")
    await show_filter_settings(callback, state)


@router.callback_query(F.data == "filter:keyword")
async def cb_filter_keyword(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SearchStates.entering_keyword)
    await callback.message.edit_text(
        "📝 <b>Введи ключевое слово для поиска:</b>\n<i>(напр. пуховик, Nike Air, джинсы мом)</i>",
        reply_markup=back_to_filters_kb(),
    )
    await callback.answer()


@router.message(SearchStates.entering_keyword)
async def process_keyword(message: Message, state: FSMContext) -> None:
    keyword = message.text.strip()
    await state.update_data(keyword=keyword)
    await message.answer(f"✅ Ключевое слово сохранено: <b>{keyword}</b>")
    await show_filter_settings(message, state)


@router.callback_query(F.data == "filter:category")
async def cb_filter_category(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SearchStates.entering_category_query)
    await callback.message.edit_text(
        "📁 <b>Введи категорию:</b>\n<i>(напр. кроссовки, платье, куртка, джинсы)</i>",
        reply_markup=back_to_filters_kb(),
    )
    await callback.answer()


@router.message(SearchStates.entering_category_query)
async def process_category_query(message: Message, state: FSMContext) -> None:
    query = message.text.strip()
    data = await state.get_data()
    shop = data.get("shop", "fruitsfamily")

    categories = get_categories_for_shop(shop, query)

    if not categories:
        await message.answer("😕 Категории не найдены. Попробуй другой запрос.", reply_markup=back_to_filters_kb())
        return

    await message.answer(
        f"📁 <b>Найдено {len(categories)} категорий:</b>",
        reply_markup=categories_kb(categories),
    )


@router.callback_query(F.data.startswith("category:"))
async def cb_category_selected(callback: CallbackQuery, state: FSMContext) -> None:
    slug = callback.data.split(":", 1)[1]
    await state.update_data(category=slug)
    await callback.answer(f"✅ Категория: {slug}")
    await show_filter_settings(callback, state)

@router.callback_query(F.data == "filter:brand")
async def cb_filter_brand(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SearchStates.entering_brand)
    await callback.message.edit_text(
        "🏷 <b>Введи название бренда:</b>\n<i>(напр. Nike, Adidas, Gucci)</i>",
        reply_markup=back_to_filters_kb(),
    )
    await callback.answer()


@router.message(SearchStates.entering_brand)
async def process_brand(message: Message, state: FSMContext) -> None:
    brand = message.text.strip()
    await state.update_data(brand=brand)
    await message.answer(f"✅ Бренд сохранён: <b>{brand}</b>")
    await show_filter_settings(message, state)


@router.callback_query(F.data == "filter:price")
async def cb_filter_price(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SearchStates.setting_filters)
    data = await state.get_data()
    pmin = data.get("price_min", "—")
    pmax = data.get("price_max", "—")
    await callback.message.edit_text(
        f"💴 <b>Фильтр по цене:</b>\n<i>Текущие: от {pmin} до {pmax}</i>",
        reply_markup=price_filter_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "price:min")
async def cb_price_min(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SearchStates.entering_price_min)
    await callback.message.edit_text(
        "📉 <b>Введи минимальную цену:</b>",
        reply_markup=back_to_filters_kb(),
    )
    await callback.answer()


@router.message(SearchStates.entering_price_min)
async def process_price_min(message: Message, state: FSMContext) -> None:
    text = message.text.strip().replace(" ", "")
    if not text.isdigit():
        await message.answer("❌ Введи число, например: <code>1000</code>")
        return
    await state.update_data(price_min=int(text))
    await message.answer(f"✅ Минимальная цена: <b>{int(text):,}</b>".replace(",", " "))
    await show_filter_settings(message, state)


@router.callback_query(F.data == "price:max")
async def cb_price_max(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SearchStates.entering_price_max)
    await callback.message.edit_text(
        "📈 <b>Введи максимальную цену:</b>",
        reply_markup=back_to_filters_kb(),
    )
    await callback.answer()


@router.message(SearchStates.entering_price_max)
async def process_price_max(message: Message, state: FSMContext) -> None:
    text = message.text.strip().replace(" ", "")
    if not text.isdigit():
        await message.answer("❌ Введи число, например: <code>10000</code>")
        return
    await state.update_data(price_max=int(text))
    await message.answer(f"✅ Максимальная цена: <b>{int(text):,}</b>".replace(",", " "))
    await show_filter_settings(message, state)


@router.callback_query(F.data == "price:reset")
async def cb_price_reset(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    data.pop("price_min", None)
    data.pop("price_max", None)
    await state.set_data(data)
    await callback.answer("🗑 Фильтр по цене сброшен!", show_alert=True)
    await show_filter_settings(callback, state)


@router.callback_query(F.data == "filter:save")
async def cb_filter_save(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if not data.get("shop"):
        await callback.answer("⚠️ Сначала выбери магазин!", show_alert=True)
        return

    await state.set_state(SearchStates.saving_preset_name)
    await callback.message.edit_text(
        "💾 <b>Сохранить ссылку</b>\n\nВведи название для набора фильтров:",
        reply_markup=back_to_filters_kb(),
    )
    await callback.answer()


@router.message(SearchStates.saving_preset_name)
async def process_preset_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()[:64]
    data = await state.get_data()
    tg_id = message.from_user.id

    await save_preset(tg_id=tg_id, name=name, filters=data)

    filters_summary = _format_filters(data)
    await message.answer(f"✅ <b>Ссылка \"{name}\" сохранена!</b>\n\n{filters_summary}")
    await show_filter_settings(message, state)

@router.callback_query(F.data == "filter:search")
async def cb_do_search(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    shop = data.get("shop")

    if not shop:
        await callback.answer("⚠️ Сначала выбери магазин!", show_alert=True)
        return

    await state.set_state(SearchStates.searching)
    await callback.answer()

    status_msg = await callback.message.answer(
        f"🔍 <b>Ищу товары в {SHOP_NAMES.get(shop, shop)}...</b>\n<i>Это может занять некоторое время.</i>"
    )

    try:
        results = await run_search(shop=shop, filters=data)
    except Exception as e:
        await status_msg.edit_text(
            f"❌ <b>Ошибка при поиске:</b>\n<code>{str(e)[:200]}</code>\n\nПопробуй изменить фильтры."
        )
        await show_filter_settings(callback, state)
        return

    if not results:
        await status_msg.edit_text(
            "😕 <b>Товары не найдены.</b>\n\nПопробуй изменить фильтры или другой магазин."
        )
        await show_filter_settings(callback, state)
        return

    tg_id = callback.from_user.id
    _results_cache[tg_id] = results

    await status_msg.edit_text(f"🎉 <b>Найдено {len(results)} товаров!</b> Показываю первые {min(BATCH_SIZE, len(results))}...")
    await send_results_batch(callback.message, results, offset=0)
    await state.set_state(SearchStates.setting_filters)


@router.callback_query(F.data.startswith("results:more:"))
async def cb_results_more(callback: CallbackQuery) -> None:
    offset = int(callback.data.split(":")[2])
    tg_id = callback.from_user.id
    results = _results_cache.get(tg_id)

    if not results:
        await callback.answer("❌ Результаты устарели. Выполни новый поиск.", show_alert=True)
        return

    await callback.answer()
    await send_results_batch(callback.message, results, offset=offset)


@router.callback_query(F.data == "filter:monitor")
async def cb_filter_monitor(callback: CallbackQuery, state: FSMContext) -> None:
    from inline import monitor_interval_kb
    data = await state.get_data()
    if not data.get("shop"):
        await callback.answer("⚠️ Сначала выбери магазин и сохрани ссылку!", show_alert=True)
        return
    await callback.message.edit_text(
        "🔔 <b>Мониторинг 24/7</b>\n\n"
        "Бот будет автоматически искать товары по этим фильтрам и присылать новые находки.\n\n"
        "⚠️ Мониторинг работает только для <b>сохранённых ссылок</b>.\n"
        "Сначала сохрани ссылку через 💾Сохранить, затем включи мониторинг из меню Мои ссылки.",
        reply_markup=monitor_interval_kb(),
    )
    await callback.answer()