"""Paste business logic — CRUD, view counting, expiration, and cleanup."""

import logging
from sqlalchemy import select, func, or_, update
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timedelta, timezone
from prometheus_client import Gauge

from app.models import Paste
from app.schemas import PasteCreate
from app.core.database import redis_client

logger = logging.getLogger(__name__)

pastebin_total_pastes = Gauge("pastebin_total_pastes", "Total number of pastes")
pastebin_active_pastes = Gauge("pastebin_active_pastes", "Number of active (non-expired) pastes")
pastebin_pastes_today = Gauge("pastebin_pastes_today", "Number of pastes created today")


class PasteService:
    """Handles all paste operations against the database."""

    EXPIRATION_MAP = {
        "10min": timedelta(minutes=10),
        "1hr": timedelta(hours=1),
        "1day": timedelta(days=1),
        "1week": timedelta(weeks=1),
        "never": None,
    }

    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _is_expired(paste: Paste) -> bool:
        """Check if a paste has passed its expiration time."""
        if paste.expires_at is None:
            return False
        return paste.expires_at.replace(tzinfo=None) < datetime.now(timezone.utc).replace(tzinfo=None)

    async def create_paste(self, paste_data: PasteCreate) -> Paste:
        """Create a new paste, setting expires_at if expiration is not 'never'."""
        paste = Paste(
            title=paste_data.title,
            content=paste_data.content,
            language=paste_data.language,
            expiration=paste_data.expiration.value,
        )

        if paste_data.expiration != "never":
            paste.expires_at = datetime.now(timezone.utc) + self.EXPIRATION_MAP[paste_data.expiration.value]

        self.db.add(paste)
        await self.db.commit()
        await self.db.refresh(paste)

        return paste

    async def get_paste(self, paste_id: str) -> Paste | None:
        """Fetch paste by ID. Deletes if expired. Does NOT increment view count."""
        result = await self.db.execute(
            select(Paste).where(Paste.id == paste_id)
        )
        paste = result.scalar_one_or_none()

        if paste and self._is_expired(paste):
            await self.delete_paste(paste.id)
            return None

        return paste

    async def delete_paste(self, paste_id: str) -> bool:
        """Delete a paste and clear its cache entries. Returns True if found."""
        result = await self.db.execute(
            select(Paste).where(Paste.id == paste_id)
        )
        paste = result.scalar_one_or_none()

        if paste:
            await self.db.delete(paste)
            await self.db.commit()
            try:
                pipe = redis_client.pipeline()
                pipe.delete(f"paste:{paste_id}")
                pipe.delete(f"share:{paste.share_key}")
                await pipe.execute()
            except Exception as e:
                logger.warning("Failed to clear Redis cache for paste %s: %s", paste_id, e)
            return True

        return False

    async def get_paste_by_share_key(self, share_key: str) -> Paste | None:
        """Fetch paste by share key. Increments view count. Deletes if expired."""
        result = await self.db.execute(
            select(Paste).where(Paste.share_key == share_key)
        )
        paste = result.scalar_one_or_none()

        if paste and self._is_expired(paste):
            await self.delete_paste(paste.id)
            return None

        if paste:
            await self.db.execute(
                update(Paste).where(Paste.id == paste.id).values(views=Paste.views + 1)
            )
            await self.db.commit()
            await self.db.refresh(paste)

        return paste

    async def list_pastes(
        self,
        page: int = 1,
        per_page: int = 20,
        language: str | None = None,
        search: str | None = None,
    ) -> tuple[list[Paste], int]:
        """List non-expired pastes with optional language/search filters and pagination."""
        query = select(Paste).where(
            or_(
                Paste.expires_at.is_(None),
                Paste.expires_at > datetime.now(timezone.utc),
            )
        )

        if language:
            query = query.where(Paste.language == language)

        if search:
            query = query.where(
                Paste.content.ilike(f"%{search}%") |
                Paste.title.ilike(f"%{search}%")
            )

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar()

        query = query.order_by(Paste.created_at.desc())
        query = query.offset((page - 1) * per_page).limit(per_page)

        result = await self.db.execute(query)
        pastes = result.scalars().all()

        return pastes, total

    async def get_stats(self) -> dict:
        """Aggregate paste counts: total, active, today, and top languages."""
        total = (await self.db.execute(select(func.count(Paste.id)))).scalar()
        active = (await self.db.execute(
            select(func.count(Paste.id)).where(
                or_(
                    Paste.expires_at.is_(None),
                    Paste.expires_at > datetime.now(timezone.utc),
                )
            )
        )).scalar()

        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        pastes_today = (await self.db.execute(
            select(func.count(Paste.id)).where(Paste.created_at >= today)
        )).scalar()

        top_langs = (await self.db.execute(
            select(Paste.language, func.count(Paste.id))
            .group_by(Paste.language)
            .order_by(func.count(Paste.id).desc())
            .limit(10)
        )).all()

        pastebin_total_pastes.set(total)
        pastebin_active_pastes.set(active)
        pastebin_pastes_today.set(pastes_today)

        return {
            "total_pastes": total,
            "active_pastes": active,
            "pastes_today": pastes_today,
            "top_languages": [{"language": lang, "count": count} for lang, count in top_langs],
        }


async def cleanup_expired_pastes(db: AsyncSession | None = None) -> int:
    """Delete all pastes past their expires_at. Runs every 60s from the background task."""
    if db is not None:
        return await _cleanup(db)
    from app.core.database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        return await _cleanup(session)


async def _cleanup(db: AsyncSession):
    """Internal cleanup logic for expired pastes."""
    result = await db.execute(
        select(Paste.id).where(
            Paste.expires_at.isnot(None),
            Paste.expires_at < datetime.now(timezone.utc),
        )
    )
    expired_ids = [row[0] for row in result.all()]

    if not expired_ids:
        return 0

    try:
        pipe = redis_client.pipeline()
        for paste_id in expired_ids:
            pipe.delete(f"paste:{paste_id}")
        await pipe.execute()
    except Exception as e:
        logger.warning("Failed to clear Redis cache for %d expired pastes: %s", len(expired_ids), e)

    await db.execute(
        Paste.__table__.delete().where(Paste.id.in_(expired_ids))
    )
    await db.commit()

    return len(expired_ids)
