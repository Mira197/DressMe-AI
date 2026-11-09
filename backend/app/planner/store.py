"""Persistent jobs; one API worker owns orchestration for this local MVP."""
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, String, select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class PlannerJob(Base):
    __tablename__ = 'planner_jobs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[str] = mapped_column(String(40), index=True)
    payload: Mapped[dict] = mapped_column(JSON)


class JobStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def initialize(self, recover: bool = True):
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        if recover:
            # Completed plans survive restart. Interrupted tasks are never silently
            # replayed against new weather or a different model version.
            async with self.sessions.begin() as session:
                for row in (await session.scalars(select(PlannerJob))).all():
                    if row.payload['status'] in ('queued', 'running'):
                        row.payload = {**row.payload, 'status': 'failed', 'updated_at': now(),
                                       'error': 'Calcul interrompu par un redémarrage. Relancez la demande.'}

    async def create(self, request: dict, *, catalog: dict | None = None, revision: dict | None = None) -> dict:
        job = dict(id=str(uuid4()), created_at=now(), updated_at=now(), status='queued',
                   request=request, result=None, error=None, needs_input=[], trace=[], phase='queued',
                   packed_item_ids=[])
        if catalog is not None:
            job['catalog'] = deepcopy(catalog)
        if revision is not None:
            job['revision'] = deepcopy(revision)
        async with self.sessions.begin() as session:
            session.add(PlannerJob(id=job['id'], created_at=job['created_at'], payload=job))
        return job

    async def get(self, job_id: str) -> dict | None:
        async with self.sessions() as session:
            row = await session.get(PlannerJob, job_id)
            return deepcopy(row.payload) if row else None

    async def list(self, limit: int = 50) -> list[dict]:
        async with self.sessions() as session:
            rows = await session.scalars(select(PlannerJob).order_by(PlannerJob.created_at.desc()).limit(limit))
            return [deepcopy(row.payload) for row in rows]

    async def update(self, job_id: str, patch: dict, allowed_statuses: tuple | None = None) -> dict:
        async with self.sessions.begin() as session:
            row = await session.scalar(select(PlannerJob).where(PlannerJob.id == job_id).with_for_update())
            if not row:
                raise KeyError(job_id)
            if allowed_statuses is None or row.payload['status'] in allowed_statuses:
                row.payload = {**deepcopy(row.payload), **patch, 'updated_at': now()}
            return deepcopy(row.payload)
