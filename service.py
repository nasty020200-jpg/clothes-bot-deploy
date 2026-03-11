from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import settings
from bot_models import Base, Preset, User

engine = create_async_engine(settings.DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_or_create_user(tg_id, username=None, full_name=None, force_allow=False):
    async with async_session() as session:
        result = await session.execute(select(User).where(User.id == tg_id))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(id=tg_id, username=username, full_name=full_name, is_allowed=force_allow)
            session.add(user)
            await session.commit()
            await session.refresh(user)
        elif force_allow and not user.is_allowed:
            user.is_allowed = True
            await session.commit()
            await session.refresh(user)
        return user


async def is_user_allowed(tg_id: int) -> bool:
    async with async_session() as session:
        result = await session.execute(select(User.is_allowed).where(User.id == tg_id))
        val = result.scalar_one_or_none()
        return bool(val)


async def allow_user_by_id(tg_id: int) -> bool:
    async with async_session() as session:
        result = await session.execute(select(User).where(User.id == tg_id))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(id=tg_id, is_allowed=True)
            session.add(user)
        else:
            user.is_allowed = True
        await session.commit()
        return True


async def allow_user_by_username(username: str) -> User | None:
    clean = username.lstrip("@")
    async with async_session() as session:
        result = await session.execute(select(User).where(User.username == clean))
        user = result.scalar_one_or_none()
        if user is None:
            return None
        user.is_allowed = True
        await session.commit()
        await session.refresh(user)
        return user


async def get_user_presets(tg_id: int) -> list[Preset]:
    async with async_session() as session:
        result = await session.execute(
            select(Preset).where(Preset.user_id == tg_id).order_by(Preset.id)
        )
        return list(result.scalars().all())


async def save_preset(tg_id: int, name: str, filters: dict) -> Preset:
    async with async_session() as session:
        preset = Preset(
            user_id=tg_id,
            name=name,
            shop=filters.get("shop"),
            keyword=filters.get("keyword"),
            category=filters.get("category"),
            brand=filters.get("brand"),
            price_min=filters.get("price_min"),
            price_max=filters.get("price_max"),
        )
        session.add(preset)
        await session.commit()
        await session.refresh(preset)
        return preset


async def delete_preset(preset_id: int, tg_id: int) -> bool:
    async with async_session() as session:
        result = await session.execute(
            select(Preset).where(Preset.id == preset_id, Preset.user_id == tg_id)
        )
        preset = result.scalar_one_or_none()
        if preset is None:
            return False
        await session.delete(preset)
        await session.commit()
        return True


async def get_preset_by_id(preset_id: int) -> Preset | None:
    async with async_session() as session:
        result = await session.execute(select(Preset).where(Preset.id == preset_id))
        return result.scalar_one_or_none()



async def set_preset_monitoring(preset_id: int, tg_id: int,
                                 is_monitored: bool, interval: int = 60) -> Preset | None:
    async with async_session() as session:
        result = await session.execute(
            select(Preset).where(Preset.id == preset_id, Preset.user_id == tg_id)
        )
        preset = result.scalar_one_or_none()
        if preset is None:
            return None
        preset.is_monitored = is_monitored
        preset.monitor_interval = interval
        if is_monitored:
            preset.last_monitored_at = None
        await session.commit()
        await session.refresh(preset)
        return preset


async def get_all_monitored_presets() -> list[Preset]:
    async with async_session() as session:
        result = await session.execute(
            select(Preset).where(Preset.is_monitored == True)
        )
        return list(result.scalars().all())


async def update_last_monitored(preset_id: int) -> None:
    async with async_session() as session:
        result = await session.execute(select(Preset).where(Preset.id == preset_id))
        preset = result.scalar_one_or_none()
        if preset:
            preset.last_monitored_at = datetime.utcnow()
            await session.commit()