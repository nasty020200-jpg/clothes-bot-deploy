from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import settings
from service import allow_user_by_id, allow_user_by_username

router = Router()


@router.message(Command("add"))
async def cmd_add(message: Message):
    if message.from_user.id != settings.ADMIN_ID:
        await message.answer("⛔️ Эта команда только для администратора.")
        return

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(
            "ℹ️ Использование:\n"
            "<code>/add @username</code> — выдать доступ по юзернейму\n"
            "<code>/add 123456789</code> — выдать доступ по Telegram ID"
        )
        return

    target = args[1].strip()

    if target.lstrip("-").isdigit():
        tg_id = int(target)
        await allow_user_by_id(tg_id)
        await message.answer(f"✅ Доступ выдан пользователю с ID <code>{tg_id}</code>.")
        return

    user = await allow_user_by_username(target)
    if user is None:
        await message.answer(
            f"❌ Пользователь <code>{target}</code> не найден в базе данных.\n\n"
            "Попроси его сначала написать <code>/start</code> боту, затем повтори команду."
        )
    else:
        name = f"@{user.username}" if user.username else f"ID {user.id}"
        await message.answer(f"✅ Доступ выдан пользователю {name}.")
