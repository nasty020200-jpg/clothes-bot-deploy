from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def main_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍Поиск"), KeyboardButton(text="💾Мои ссылки")],
            [KeyboardButton(text="🏠Главная")],
        ],
        resize_keyboard=True,
    )
