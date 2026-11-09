"""Explicit hosting lifecycle; no service, port or storage opened on import."""
from contextlib import asynccontextmanager
from threading import RLock


class BO4ApplicationLifecycle:
    def __init__(self, factory, *, workers=1, local_storage=True):
        if type(workers) is not int or workers<1:raise ValueError('Positive worker count required')
        if local_storage and workers!=1:raise ValueError('Local Qdrant requires one worker; use a server client for multiple workers')
        self.factory=factory
        self.service=None
        self.lock=RLock()

    def startup(self):
        with self.lock:
            if self.service is None:self.service=self.factory()
            return self.service

    def shutdown(self):
        with self.lock:
            if self.service is not None:
                self.service.close()
                self.service=None

    @asynccontextmanager
    async def lifespan(self,app):
        app.state.bo4_service=self.startup()
        try:yield
        finally:
            self.shutdown()
            app.state.bo4_service=None
