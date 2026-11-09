import asyncio
import secrets
from copy import deepcopy
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.app.planner.schemas import PlannerRequest, ShortText
from backend.app.planner.catalogs import get_catalog, catalog_choices, asset_path, partner_asset_path, CatalogUnavailable


class Selection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    event_id: str = Field(min_length=1, max_length=100)
    outfit_id: str = Field(min_length=1, max_length=100)
    scenario_id: str = Field(default='primary', min_length=1, max_length=80)


class PackingItemState(BaseModel):
    model_config = ConfigDict(extra='forbid')
    packed: bool = Field(strict=True)


class WeekRepair(BaseModel):
    model_config = ConfigDict(extra='forbid')
    unavailable_item_ids: list[str] = Field(default_factory=list, max_length=100)
    locked_event_ids: list[str] = Field(default_factory=list, max_length=14)


class PlanName(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: ShortText


class JobController:
    def __init__(self, store, pipeline, settings, dispatch_enabled=True):
        self.store, self.pipeline, self.settings = store, pipeline, settings
        self.dispatch_enabled = dispatch_enabled
        self.tasks = set()
        self.selection_lock = asyncio.Lock()

    def start(self, job_id):
        if self.dispatch_enabled:
            task = asyncio.create_task(self.dispatch(job_id))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)

    async def dispatch(self, job_id):
        try:
            if self.settings.PLANNER_EXECUTOR == 'direct':
                await self.store.update(job_id, {'trace': [dict(event='executor', mode='direct')]})
                await self.pipeline.context(job_id)
                await self.pipeline.planning(job_id)
            elif self.settings.PLANNER_EXECUTOR == 'n8n':
                await self.store.update(job_id, {'trace': [dict(event='executor', mode='n8n')]})
                async with httpx.AsyncClient(timeout=20) as client:
                    response = await client.post(self.settings.N8N_WEBHOOK_URL, json={'job_id': job_id})
                    response.raise_for_status()
            else:
                raise ValueError('PLANNER_EXECUTOR doit être n8n ou direct.')
        except (httpx.HTTPError, ValueError):
            await self.store.update(job_id, dict(status='failed', error='Workflow n8n inaccessible ou non publié. Vérifiez les services et importez le workflow.'),
                                    allowed_statuses=('queued', 'running'))

    async def watchdog(self):
        while True:
            await asyncio.sleep(15)
            for job in await self.store.list(limit=1000):
                elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(job['created_at'])).total_seconds()
                if job['status'] in ('queued', 'running') and elapsed > self.settings.JOB_TIMEOUT_SECONDS:
                    await self.store.update(job['id'], dict(status='failed', error='Délai du workflow dépassé. Vérifiez n8n et les modèles puis relancez.'),
                                            allowed_statuses=('queued', 'running'))


def make_router(controller: JobController):
    router = APIRouter(prefix='/api/planner', tags=['BO6 Planner'])
    store, pipeline, settings = controller.store, controller.pipeline, controller.settings

    async def internal_auth(x_dressme_token: str = Header(default='')):
        if not settings.INTERNAL_API_TOKEN or not secrets.compare_digest(x_dressme_token, settings.INTERNAL_API_TOKEN):
            raise HTTPException(401, 'Jeton interne invalide.')

    async def find_job(job_id):
        job = await store.get(job_id)
        if not job:
            raise HTTPException(404, 'Plan introuvable.')
        job.setdefault('catalog', get_catalog('demo'))
        job.setdefault('packed_item_ids', [])
        return job

    @router.get('/catalog')
    async def catalog(catalog_id: str = 'demo'):
        try:
            return {**get_catalog(catalog_id), 'choices': catalog_choices()}
        except CatalogUnavailable as error:
            raise HTTPException(422, str(error)) from error

    @router.get('/catalog/images/{garment_id}')
    async def catalog_image(garment_id: str, sha256: str | None = Query(default=None, pattern=r'^[a-f0-9]{64}$')):
        try:
            path = asset_path(garment_id, sha256)
            return FileResponse(path, media_type='image/png' if path.suffix == '.png' else 'image/jpeg')
        except CatalogUnavailable as error:
            raise HTTPException(404, str(error)) from error

    @router.get('/catalog/partners/images/{garment_id}')
    async def partner_image(garment_id: str, sha256: str | None = Query(default=None, pattern=r'^[a-f0-9]{64}$')):
        from PIL import Image
        try:
            path = partner_asset_path(garment_id, sha256)
            with Image.open(path) as image:
                media_type = {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}[image.format]
            return FileResponse(path, media_type=media_type)
        except (CatalogUnavailable, OSError, KeyError) as error:
            raise HTTPException(404, 'Photo BO1 indisponible.') from error

    @router.post('/jobs', status_code=202)
    async def create_job(request: PlannerRequest):
        try:
            snapshot = get_catalog(request.catalog_id)
        except CatalogUnavailable as error:
            raise HTTPException(422, str(error)) from error
        known = {g['id'] for g in snapshot['garments']}
        unknown = set(request.excluded_item_ids) - known
        if unknown:
            raise HTTPException(422, 'Vêtements inconnus : ' + ', '.join(sorted(unknown)))
        job = await store.create(request.model_dump(mode='json'), catalog=snapshot)
        job = await store.update(job['id'], {'runtime': {'executor': settings.PLANNER_EXECUTOR,
            'ai_enabled': settings.AI_ENABLED, 'ollama_model': settings.OLLAMA_MODEL,
            'rag_model': 'intfloat/multilingual-e5-small', 'clip_model': 'openai/clip-vit-base-patch32'}})
        controller.start(job['id'])
        return job

    @router.get('/jobs')
    async def list_jobs():
        jobs = await store.list()
        for job in jobs:
            job.setdefault('catalog', get_catalog('demo'))
            job.setdefault('packed_item_ids', [])
        return {'jobs': jobs}

    @router.post('/jobs/{job_id}/revisions', status_code=202)
    async def revise_job(job_id: str, request: PlannerRequest):
        async with controller.selection_lock:
            parent = await find_job(job_id)
            if parent['status'] in ('queued', 'running'):
                raise HTTPException(409, 'Attendez la fin du calcul avant de modifier ce plan.')
            if request.mode != parent['request']['mode'] or request.catalog_id != parent['request'].get('catalog_id', 'demo'):
                raise HTTPException(422, 'Une nouvelle version conserve le parcours et la garde-robe du plan original.')
            snapshot = parent['catalog']
            unknown = set(request.excluded_item_ids) - {g['id'] for g in snapshot['garments']}
            if unknown:
                raise HTTPException(422, 'Vêtements exclus inconnus dans la garde-robe du plan original.')
            previous = parent.get('revision') or {}
            revision = {'parent_id': parent['id'], 'root_id': previous.get('root_id', parent['id']),
                        'number': previous.get('number', 1) + 1,
                        'baseline': {'request': parent['request'], 'result': parent.get('result')}}
            job = await store.create(request.model_dump(mode='json'), catalog=snapshot, revision=revision)
            job = await store.update(job['id'], {'runtime': {'executor': settings.PLANNER_EXECUTOR,
                'ai_enabled': settings.AI_ENABLED, 'ollama_model': settings.OLLAMA_MODEL,
                'rag_model': 'intfloat/multilingual-e5-small', 'clip_model': 'openai/clip-vit-base-patch32'}})
        controller.start(job['id'])
        return job

    @router.post('/jobs/{job_id}/repair', status_code=202)
    async def repair_week(job_id: str, value: WeekRepair):
        async with controller.selection_lock:
            parent = await find_job(job_id)
            result = parent.get('result') or {}
            if parent['status'] != 'completed' or parent['request']['mode'] != 'week' or result.get('status') not in ('optimal', 'feasible'):
                raise HTTPException(409, 'Une semaine terminée et réalisable est requise.')
            event_ids = {e['id'] for e in parent['request']['events']}
            garment_ids = {g['id'] for g in parent['catalog']['garments']}
            if (len(set(value.locked_event_ids)) != len(value.locked_event_ids)
                    or len(set(value.unavailable_item_ids)) != len(value.unavailable_item_ids)
                    or not set(value.locked_event_ids) <= event_ids
                    or not set(value.unavailable_item_ids) <= garment_ids):
                raise HTTPException(422, 'Identifiants inconnus ou répétés.')
            request = deepcopy(parent['request'])
            request['excluded_item_ids'] = sorted(set(request['excluded_item_ids']) | set(value.unavailable_item_ids))
            PlannerRequest.model_validate(request)
            previous = parent.get('revision') or {}
            revision = dict(parent_id=parent['id'], root_id=previous.get('root_id', parent['id']),
                number=previous.get('number', 1) + 1, baseline=dict(request=parent['request'], result=result))
            job = await store.create(request, catalog=parent['catalog'], revision=revision)
            job = await store.update(job['id'], dict(repair=dict(
                selections={a['event_id']: a['selected_outfit_id'] for a in result['assignments']},
                locked_event_ids=value.locked_event_ids, contexts=result['contexts']), runtime=parent.get('runtime', {})))
        controller.start(job['id'])
        return job

    @router.get('/jobs/{job_id}')
    async def get_job(job_id: str):
        return await find_job(job_id)

    @router.put('/jobs/{job_id}/name')
    async def rename_job(job_id: str, value: PlanName):
        # A display label does not alter the request, catalog, solver or traces.
        async with controller.selection_lock:
            await find_job(job_id)
            return await store.update(job_id, {'display_name': value.name})

    @router.get('/jobs/{job_id}/print', response_class=HTMLResponse)
    async def print_job(job_id: str):
        from .printout import printable
        job = await find_job(job_id)
        if job['status'] != 'completed' or not job.get('result') or not job['result']['assignments']:
            raise HTTPException(409, 'Un plan terminé avec des tenues est requis pour cette fiche.')
        return HTMLResponse(printable(job), headers={
            'Content-Security-Policy': "default-src 'none'; img-src 'self' http: https:; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
            'Cache-Control': 'no-store',
        })

    @router.get('/jobs/{job_id}/export')
    async def export_job(job_id: str):
        job = await find_job(job_id)
        return JSONResponse(job, headers={'Content-Disposition': f'attachment; filename="dressme-{job["id"]}.json"', 'Cache-Control': 'no-store'})

    @router.put('/jobs/{job_id}/packing/items/{item_id}')
    async def set_packing_item(job_id: str, item_id: str, state: PackingItemState):
        # The local MVP has one API worker. Share the selection lock so concurrent
        # item edits merge with the latest stored state without replacing a plan.
        async with controller.selection_lock:
            job = await find_job(job_id)
            result = job.get('result')
            if (job['status'] != 'completed' or not result or result['mode'] != 'packing'
                    or result['status'] not in ('optimal', 'feasible')):
                raise HTTPException(409, 'Une valise calculée et réalisable est requise pour cocher les pièces.')
            items = result['packing_item_ids']
            if item_id not in items:
                raise HTTPException(422, 'Cette pièce ne fait pas partie de la valise calculée.')
            checked = set(job.get('packed_item_ids', []))
            if state.packed:
                checked.add(item_id)
            else:
                checked.discard(item_id)
            # Keep the packing list order and save preparation separately from
            # solver output: ticking an item does not change its optimality.
            return await store.update(job_id, {'packed_item_ids': [item for item in items if item in checked]})

    @router.put('/jobs/{job_id}/selection')
    async def select_outfit(job_id: str, selection: Selection):
        async with controller.selection_lock:
            job = await find_job(job_id)
            if job['status'] != 'completed' or not job.get('result'):
                raise HTTPException(409, 'Le calcul doit être terminé avant de choisir une tenue.')
            result = deepcopy(job['result'])
            assignments = result['assignments']
            if selection.scenario_id != 'primary':
                scenario = next((s for s in result.get('plan_b', {}).get('scenarios', []) if s['id'] == selection.scenario_id), None)
                if not scenario:
                    raise HTTPException(422, 'Scénario inconnu dans ce plan.')
                assignments = scenario['assignments']
            assignment = next((a for a in assignments if a['event_id'] == selection.event_id), None)
            if not assignment:
                raise HTTPException(422, 'Événement inconnu dans ce plan.')
            option = next((o for o in assignment['options'] if o['outfit_id'] == selection.outfit_id), None)
            if not option:
                raise HTTPException(422, 'Cette tenue ne fait pas partie des propositions admissibles.')
            if result['mode'] == 'packing' and not set(option['item_ids']) <= set(result['packing_item_ids']):
                raise HTTPException(409, 'Cette tenue exige des vêtements absents de la valise.')
            if selection.event_id in job.get('repair', {}).get('locked_event_ids', []) and selection.outfit_id != assignment['selected_outfit_id']:
                raise HTTPException(409, 'Cette activité est verrouillée dans la réparation.')
            assignment['selected_outfit_id'] = selection.outfit_id
            if result.get('repair'):
                baseline = job['repair']['selections']
                result['repair']['changes'] = [dict(event_id=a['event_id'], before=baseline[a['event_id']], after=a['selected_outfit_id']) for a in assignments if a['selected_outfit_id'] != baseline[a['event_id']]]
                result['repair']['minimum_changes_proven'] = False
            if result.get('plan_b') and selection.scenario_id == 'primary':
                result['plan_b']['scenarios'][0]['assignments'] = deepcopy(result['assignments'])
            if result['mode'] == 'week':
                from .variety import summary
                result['variety'] = summary(result['assignments'], {g['id']: g for g in job['catalog']['garments']})
            result['manual_selection'] = True
            result.setdefault('initial_solver', result['solver'])
            result['solver'] = {'status': 'MANUAL_SELECTION'}
            result['status'] = 'feasible'
            result['explanation'] = 'Votre sélection a été enregistrée. Les contraintes restent vérifiées ; l’optimalité initiale ne s’applique plus à ce choix manuel.'
            return await store.update(job_id, {'result': result})

    @router.post('/internal/{job_id}/context', dependencies=[Depends(internal_auth)])
    async def run_context(job_id: str, x_n8n_execution_id: str = Header(default='', max_length=80)):
        job = await find_job(job_id)
        if x_n8n_execution_id and job['phase'] == 'queued':
            await store.update(job_id, {'trace': job['trace'] + [dict(event='workflow', executor='n8n',
                execution_id=x_n8n_execution_id, workflow_id='BO6PlannerV1')]}, allowed_statuses=('queued',))
        result = await pipeline.context(job_id)
        return {'job_id': job_id, 'status': result['status']}

    @router.post('/internal/{job_id}/planning', dependencies=[Depends(internal_auth)])
    async def run_planning(job_id: str):
        await find_job(job_id)
        result = await pipeline.planning(job_id)
        return {'job_id': job_id, 'status': result['status']}

    return router
