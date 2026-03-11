from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from service import is_user_allowed
from inline import main_inline_kb
from reply import main_reply_kb

router = Router()

WELCOME_TEXT = (
    "🛍<b>Clothes Parser Bot</b>\n\n"
    "Поиск товаров из различных магазинов по определённым фильтрам\\.\n\n"
    "Просто нажми <b>Поиск</b> и введи необходимые фильтры\\!"
)

WELCOME_TEXT_MD = (
    "🛍<b>Clothes Parser Bot</b>\n\n"
    "Поиск товаров из различных магазинов по определённым фильтрам.\n\n"
    "Просто нажми <b>Поиск</b> и введи необходимые фильтры!"
)


async def send_welcome(target: Message | CallbackQuery) -> None:
    if isinstance(target, Message):
        await target.answer(
            WELCOME_TEXT_MD,
            reply_markup=main_reply_kb(),
        )
        await target.answer(
            "Выбери действие:",
            reply_markup=main_inline_kb(),
        )
    elif isinstance(target, CallbackQuery):
        await target.message.answer(
            WELCOME_TEXT_MD,
            reply_markup=main_reply_kb(),
        )
        await target.message.answer(
            "Выбери действие:",
            reply_markup=main_inline_kb(),
        )
        await target.answer()


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    user_id = message.from_user.id
    allowed = await is_user_allowed(user_id)
    if not allowed:
        await message.answer(
            "⛔️ <b>Доступ закрыт</b>\n\nОбратись к администратору, чтобы получить доступ к боту.",
        )
        return
    await send_welcome(message)


@router.message(F.text == "🏠Главная")
async def btn_home(message: Message) -> None:
    await send_welcome(message)


@router.callback_query(F.data == "action:home")
async def cb_home(callback: CallbackQuery) -> None:
    await send_welcome(callback)
