import asyncio
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import settings
from backend.app.planner.api import JobController, make_router
from backend.app.planner.pipeline import PlannerPipeline
from backend.app.planner.store import JobStore

load_dotenv()


def create_app(config=None, db_engine=None, dispatch_enabled=True):
    config = config or settings
    engine = db_engine or create_async_engine(config.DATABASE_URL, pool_pre_ping=True)
    store = JobStore(engine)
    pipeline = PlannerPipeline(store, config)
    controller = JobController(store, pipeline, config, dispatch_enabled)

    @asynccontextmanager
    async def lifespan(app):
        await store.initialize()
        watchdog = asyncio.create_task(controller.watchdog())
        yield
        watchdog.cancel()
        for task in list(controller.tasks):
            task.cancel()
        await asyncio.gather(watchdog, *controller.tasks, return_exceptions=True)
        await engine.dispose()

    app = FastAPI(title='DressMe API', version='0.2.0', lifespan=lifespan)
    app.state.store, app.state.pipeline, app.state.controller = store, pipeline, controller
    app.include_router(make_router(controller))

    @app.get('/')
    def root():
        return {'message': 'DressMe API is running', 'docs': '/docs'}

    @app.get('/health')
    def health():
        return {'status': 'healthy', 'executor': config.PLANNER_EXECUTOR, 'ai_enabled': config.AI_ENABLED}

    @app.get('/db-health')
    async def db_health():
        async with engine.connect() as connection:
            result = await connection.execute(text('SELECT 1'))
            return {'database': 'connected', 'result': result.scalar()}

    return app


app = create_app()
