from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, AsyncSession

engine: AsyncEngine | None = None
async_session: async_sessionmaker[AsyncSession]