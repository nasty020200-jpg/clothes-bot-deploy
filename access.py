from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from service import get_or_create_user, is_user_allowed

EXEMPT_COMMANDS = {"/start", "/add"}


class AccessMiddleware(BaseMiddleware):
    def __init__(self, admin_id: int):
        self.admin_id = admin_id
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ):
        tg_user = None

        if isinstance(event, Message):
            tg_user = event.from_user
        elif isinstance(event, CallbackQuery):
            tg_user = event.from_user

        if tg_user is None:
            return await handler(event, data)

        is_admin = tg_user.id == self.admin_id

        await get_or_create_user(
            tg_id=tg_user.id,
            username=tg_user.username,
            full_name=tg_user.full_name,
            force_allow=is_admin,
        )

        if is_admin:
            return await handler(event, data)

        if isinstance(event, Message):
            text = (event.text or "").strip()
            if any(text.startswith(cmd) for cmd in EXEMPT_COMMANDS):
                return await handler(event, data)

        allowed = await is_user_allowed(tg_user.id)
        if not allowed:
            if isinstance(event, Message):
                await event.answer(
                    "⛔️ <b>Доступ закрыт</b>\n\nОбратись к администратору, чтобы получить доступ к боту.",
                    parse_mode="html",
                )
            elif isinstance(event, CallbackQuery):
                await event.answer("⛔️ Нет доступа. Обратись к администратору.", show_alert=True)
            return

        return await handler(event, data)
