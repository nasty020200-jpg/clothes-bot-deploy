import asyncio
import hashlib
import logging
from datetime import datetime, timedelta

from aiogram import Bot

from service import get_all_monitored_presets, update_last_monitored
from __init__ import SHOP_NAMES, run_search

logger = logging.getLogger(__name__)

_sent_items: dict[int, set[str]] = {}

PAGE_SIZE = 5


def _item_hash(item: dict) -> str:
    key = item.get("url") or item.get("title", "")
    return hashlib.md5(key.encode()).hexdigest()


def _should_run(preset) -> bool:
    if preset.last_monitored_at is None:
        return True
    elapsed = datetime.utcnow() - preset.last_monitored_at
    return elapsed >= timedelta(minutes=preset.monitor_interval)


async def _send_monitor_results(bot: Bot, user_id: int, preset, results: list[dict]) -> None:
    if not results:
        return

    shop_name = SHOP_NAMES.get(preset.shop, preset.shop)
    header = (
        f"🔔 <b>Мониторинг: {preset.name}</b>\n"
        f"<i>{shop_name} — найдено {len(results)} новых товаров</i>\n\n"
    )

    for i in range(0, len(results), PAGE_SIZE):
        chunk = results[i:i + PAGE_SIZE]

        photo_urls = [item["image_url"] for item in chunk if item.get("image_url")]
        if photo_urls:
            try:
                from aiogram.types import InputMediaPhoto
                if len(photo_urls) == 1:
                    await bot.send_photo(chat_id=user_id, photo=photo_urls[0])
                else:
                    media = [InputMediaPhoto(media=url) for url in photo_urls[:10]]
                    await bot.send_media_group(chat_id=user_id, media=media)
            except Exception:
                pass

        lines = []
        for j, item in enumerate(chunk, start=i + 1):
            title = (item["title"][:60]
                     .replace("*", "\\*").replace("[", "\\[").replace("]", "\\]").replace("_", "\\_"))
            price = item.get("price", "—")
            url = item.get("url", "")
            line = f"*{j}\\. {title}*\n{price}"
            if url:
                line += f" — [ссылка]({url})"
            lines.append(line)

        text = (header if i == 0 else "") + "\n\n".join(lines)
        try:
            await bot.send_message(
                chat_id=user_id,
                text=text,
                parse_mode="html",
                disable_web_page_preview=True,
            )
        except Exception as e:
            logger.error(f"Ошибка отправки результатов мониторинга: {e}")

        await asyncio.sleep(0.5)


async def monitor_loop(bot: Bot) -> None:
    logger.info("Планировщик мониторинга запущен.")

    while True:
        try:
            presets = await get_all_monitored_presets()

            for preset in presets:
                if not _should_run(preset):
                    continue

                shop_name = SHOP_NAMES.get(preset.shop, preset.shop)
                logger.info(
                    f"[Мониторинг] Запуск для пресета #{preset.id} "
                    f"'{preset.name}' ({shop_name}) пользователя {preset.user_id}"
                )

                try:
                    results = await run_search(shop=preset.shop, filters=preset.to_filters_dict())
                except Exception as e:
                    logger.error(f"[Мониторинг] Ошибка поиска для пресета #{preset.id}: {e}")
                    await update_last_monitored(preset.id)
                    continue

                sent = _sent_items.setdefault(preset.id, set())
                new_items = [item for item in results if _item_hash(item) not in sent]

                if new_items:
                    logger.info(
                        f"[Мониторинг] Пресет #{preset.id}: "
                        f"{len(new_items)} новых товаров из {len(results)}"
                    )
                    await _send_monitor_results(bot, preset.user_id, preset, new_items)
                    for item in new_items:
                        sent.add(_item_hash(item))
                else:
                    logger.info(f"[Мониторинг] Пресет #{preset.id}: новых товаров нет.")

                await update_last_monitored(preset.id)
                await asyncio.sleep(5)

        except Exception as e:
            logger.error(f"[Мониторинг] Ошибка в основном цикле: {e}")

        await asyncio.sleep(60)