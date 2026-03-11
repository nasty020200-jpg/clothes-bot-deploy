from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from service import delete_preset, get_preset_by_id, get_user_presets
from inline import filters_kb, main_inline_kb, presets_kb
from reply import main_reply_kb

router = Router()


async def show_presets(target: Message | CallbackQuery, tg_id: int) -> None:
    presets = await get_user_presets(tg_id)
    if not presets:
        text = "💾 <b>Мои ссылки</b>\n\nУ тебя пока нет сохранённых ссылок.\nНажми 🔍Поиск, настрой фильтры и сохрани их!"
        kb = main_inline_kb()
    else:
        text = "💾 <b>Мои ссылки</b>\n\nВыбери ссылку для загрузки или удали ненужную:"
        kb = presets_kb(presets)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=kb)
    else:
        await target.message.answer(text, reply_markup=kb)
        await target.answer()


@router.message(F.text == "💾Мои ссылки")
async def btn_presets(message: Message) -> None:
    await show_presets(message, message.from_user.id)


@router.callback_query(F.data == "action:presets")
async def cb_presets(callback: CallbackQuery) -> None:
    await show_presets(callback, callback.from_user.id)


@router.callback_query(F.data.startswith("preset:load:"))
async def cb_preset_load(callback: CallbackQuery, state: FSMContext) -> None:
    preset_id = int(callback.data.split(":")[2])
    preset = await get_preset_by_id(preset_id)
    if preset is None:
        await callback.answer("❌ Пресет не найден.", show_alert=True)
        return

    await state.update_data(
        shop=preset.shop,
        keyword=preset.keyword,
        category=preset.category,
        brand=preset.brand,
        price_min=preset.price_min,
        price_max=preset.price_max,
    )

    data = await state.get_data()
    filters_text = _format_filters(data)

    await callback.message.answer(
        f"✅ Пресет <b>{preset.name}</b> загружен!\n\n"
        f"⚙️ *Настройки поиска*\n\n"
        f"{filters_text}\n\n"
        "Добавь фильтры или нажми <b>Сбросить</b>",
        reply_markup=filters_kb(shop=preset.shop),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("preset:delete:"))
async def cb_preset_delete(callback: CallbackQuery) -> None:
    preset_id = int(callback.data.split(":")[2])
    deleted = await delete_preset(preset_id, callback.from_user.id)
    if deleted:
        await callback.answer("🗑 Пресет удалён.", show_alert=True)
    else:
        await callback.answer("❌ Пресет не найден.", show_alert=True)

    presets = await get_user_presets(callback.from_user.id)
    if not presets:
        await callback.message.edit_text(
            "💾 <b>Мои ссылки</b>\n\nУ тебя пока нет сохранённых ссылок.",
            reply_markup=main_inline_kb(),
        )
    else:
        await callback.message.edit_reply_markup(reply_markup=presets_kb(presets))


def _format_filters(data: dict) -> str:
    lines = []
    if data.get("shop"):
        from __init__ import SHOP_NAMES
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


@router.callback_query(F.data.startswith("preset:monitor:"))
async def cb_preset_monitor(callback: CallbackQuery) -> None:
    from inline import monitor_interval_kb
    preset_id = int(callback.data.split(":")[2])
    preset = await get_preset_by_id(preset_id)
    if preset is None:
        await callback.answer("❌ Пресет не найден.", show_alert=True)
        return

    status = "🔔 Включён" if preset.is_monitored else "🔕 Выключен"
    interval_text = f"Интервал: каждые {preset.monitor_interval} мин." if preset.is_monitored else ""

    await callback.message.answer(
        f"🔔 *Мониторинг: {preset.name}*\n"
        f"Статус: {status}\n{interval_text}\n\n"
        "Выбери интервал или выключи мониторинг:",
        reply_markup=_monitor_preset_kb(preset_id),
    )
    await callback.answer()


def _monitor_preset_kb(preset_id: int):
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⏱ 30 мин", callback_data=f"mon:{preset_id}:30"),
            InlineKeyboardButton(text="⏱ 1 час",  callback_data=f"mon:{preset_id}:60"),
        ],
        [
            InlineKeyboardButton(text="⏱ 3 часа",  callback_data=f"mon:{preset_id}:180"),
            InlineKeyboardButton(text="⏱ 6 часов", callback_data=f"mon:{preset_id}:360"),
        ],
        [InlineKeyboardButton(text="🔕 Выключить", callback_data=f"mon:{preset_id}:off")],
    ])


@router.callback_query(F.data.startswith("mon:"))
async def cb_set_monitor(callback: CallbackQuery) -> None:
    from service import set_preset_monitoring
    parts = callback.data.split(":")
    preset_id = int(parts[1])
    interval_raw = parts[2]

    if interval_raw == "off":
        preset = await set_preset_monitoring(preset_id, callback.from_user.id,
                                              is_monitored=False)
        if preset:
            await callback.answer("🔕 Мониторинг выключен.", show_alert=True)
        else:
            await callback.answer("❌ Пресет не найден.", show_alert=True)
        return

    interval = int(interval_raw)
    preset = await set_preset_monitoring(preset_id, callback.from_user.id,
                                          is_monitored=True, interval=interval)
    if preset:
        label = {30: "30 минут", 60: "1 час", 180: "3 часа", 360: "6 часов"}.get(interval, f"{interval} мин")
        await callback.answer(f"✅ Мониторинг включён! Интервал: {label}", show_alert=True)
    else:
        await callback.answer("❌ Пресет не найден.", show_alert=True)