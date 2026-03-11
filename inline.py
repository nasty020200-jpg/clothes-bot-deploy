from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_inline_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔍Поиск", callback_data="action:search"),
            InlineKeyboardButton(text="💾Мои ссылки", callback_data="action:presets"),
        ]
    ])


def shop_select_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Avito 🇷🇺", callback_data="shop:avito"),
            InlineKeyboardButton(text="FruitsFamily 🇰🇷", callback_data="shop:fruitsfamily"),
        ],
        [
            InlineKeyboardButton(text="Goofish 🇨🇳", callback_data="shop:goofish"),
            InlineKeyboardButton(text="Mercari 🇯🇵", callback_data="shop:mercari"),
        ],
    ])


def filters_kb(shop: str | None = None) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="📝Ключевое слово", callback_data="filter:keyword")],
        [InlineKeyboardButton(text="📁Категория", callback_data="filter:category")],
    ]
    if shop != "avito":
        rows.append([InlineKeyboardButton(text="🏷Бренд", callback_data="filter:brand")])
    rows += [
        [InlineKeyboardButton(text="💴Цена", callback_data="filter:price")],
        [
            InlineKeyboardButton(text="🗑Сбросить", callback_data="filter:reset"),
            InlineKeyboardButton(text="💾Сохранить", callback_data="filter:save"),
        ],
        [InlineKeyboardButton(text="🔍ИСКАТЬ", callback_data="filter:search")],
        [
            InlineKeyboardButton(text="🔔Мониторинг", callback_data="filter:monitor"),
            InlineKeyboardButton(text="🏠Главная", callback_data="action:home"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_to_filters_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️Назад", callback_data="filter:back")]
    ])


def price_filter_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📉Мин. цена", callback_data="price:min"),
            InlineKeyboardButton(text="📈Макс. цена", callback_data="price:max"),
        ],
        [InlineKeyboardButton(text="🗑Сбросить цену", callback_data="price:reset")],
        [InlineKeyboardButton(text="⬅️Назад", callback_data="filter:back")],
    ])


def categories_kb(categories: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=label, callback_data=f"category:{slug}")] for slug, label in categories]
    rows.append([InlineKeyboardButton(text="⬅️Назад", callback_data="filter:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def presets_kb(presets: list) -> InlineKeyboardMarkup:
    rows = []
    for p in presets:
        mon_icon = "🔔" if p.is_monitored else "📋"
        rows.append([
            InlineKeyboardButton(text=f"{mon_icon} {p.name}", callback_data=f"preset:load:{p.id}"),
            InlineKeyboardButton(text="📡", callback_data=f"preset:monitor:{p.id}"),
            InlineKeyboardButton(text="🗑", callback_data=f"preset:delete:{p.id}"),
        ])
    rows.append([InlineKeyboardButton(text="🏠Главная", callback_data="action:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def results_nav_kb(page: int, total_pages: int) -> InlineKeyboardMarkup:
    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="◀️", callback_data=f"results:page:{page - 1}"))
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="▶️", callback_data=f"results:page:{page + 1}"))

    rows = []
    if nav_row:
        rows.append(nav_row)
    rows.append([
        InlineKeyboardButton(text="🔄Новый поиск", callback_data="action:search"),
        InlineKeyboardButton(text="🏠Главная", callback_data="action:home"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def monitor_interval_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⏱ 30 мин", callback_data="monitor:30"),
            InlineKeyboardButton(text="⏱ 1 час",  callback_data="monitor:60"),
        ],
        [
            InlineKeyboardButton(text="⏱ 3 часа",  callback_data="monitor:180"),
            InlineKeyboardButton(text="⏱ 6 часов", callback_data="monitor:360"),
        ],
        [InlineKeyboardButton(text="🔕 Выключить мониторинг", callback_data="monitor:off")],
        [InlineKeyboardButton(text="⬅️Назад", callback_data="filter:back")],
    ])