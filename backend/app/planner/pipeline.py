import asyncio
import logging
from copy import deepcopy

from backend.app.planner.agents import BoundedAgent, OllamaClient
from backend.app.planner.catalogs import get_catalog, SnapshotProvider
from backend.app.planner.engine import plan
from backend.app.planner.schemas import PlannerRequest
from backend.app.planner.weather import WeatherNeedsInput, WeatherService
from backend.app.planner.store import now
from backend.app.planner.performance import measure

logger = logging.getLogger(__name__)


class PlannerPipeline:
    def __init__(self, store, settings, weather=None, llm=None):
        self.store, self.settings = store, settings
        self.weather = weather or WeatherService()
        self.llm = llm or OllamaClient(settings)
        self.model_lock = asyncio.Lock()
        self.rag = None
        self.visual = None

    async def progress(self, job_id, step, status, **extra):
        job = await self.store.get(job_id)
        if not job or job['status'] not in ('queued', 'running'):
            return
        progress = deepcopy(job.get('progress', {}))
        previous = progress.get(step, {})
        progress[step] = {**previous, 'status': status, **extra}
        if status == 'running':
            progress[step].setdefault('started_at', now())
        else:
            progress[step]['ended_at'] = now()
        await self.store.update(job_id, {'progress': progress}, allowed_statuses=('queued', 'running'))

    async def collect_context(self, request, query: str, job_id=None, trace=None) -> dict:
        contexts, needs_input, warnings = [], [], []
        weather_cache, rag_cache = {}, {}
        async def update(step, status, **extra):
            if job_id:
                await self.progress(job_id, step, status, **extra)
        await update('weather', 'running', total=len(request.events), processed=0)
        if not self.settings.AI_ENABLED:
            await update('rag', 'skipped')
        for event in request.events:
            try:
                key = (event.city.casefold(), event.date.isoformat())
                if event.manual_weather is not None:
                    with measure(trace, 'weather'):
                        weather = await self.weather.for_event(event)
                elif key in weather_cache:
                    weather = weather_cache[key]
                else:
                    with measure(trace, 'weather'):
                        weather = weather_cache[key] = await self.weather.for_event(event)
            except WeatherNeedsInput as error:
                needs_input.append(dict(event_id=event.id, reason=str(error)))
                continue
            sources = []
            if self.settings.AI_ENABLED:
                await update('rag', 'running')
                try:
                    if self.rag is None:
                        from ai.rag.service import RagService
                        self.rag = RagService(qdrant_url=self.settings.QDRANT_URL)
                    search = f'{query} {event.occasion} {request.mode} température {weather["temperature_c"]} pluie {weather["rain_probability"]} '
                    search += ' '.join(request.preferred_styles)
                    if search not in rag_cache:
                        with measure(trace, 'rag'):
                            rag_cache[search] = await asyncio.to_thread(self.rag.search, search, top_k=5)
                    sources = rag_cache[search]
                except Exception as error:
                    logger.warning('RAG unavailable: %s', type(error).__name__)
                    warnings.append('RAG indisponible : aucun conseil documentaire utilisé. Préparez les index avec scripts.prepare_ai.')
            contexts.append(dict(event_id=event.id, weather=weather, sources=sources))
            if job_id:
                await self.store.update(job_id, {'context': deepcopy(contexts)}, allowed_statuses=('running',))
            await update('weather', 'running', processed=len(contexts) + len(needs_input))
        await update('weather', 'needs_input' if needs_input else 'completed', processed=len(contexts) + len(needs_input))
        await update('rag', 'skipped' if not self.settings.AI_ENABLED or not contexts else
                     'unavailable' if warnings or not any(c['sources'] for c in contexts) else 'completed')
        return dict(contexts=contexts, needs_input=needs_input, warnings=list(dict.fromkeys(warnings)))

    async def repair_context(self, job, job_id):
        for step in ('weather', 'rag'):
            await self.progress(job_id, step, 'skipped')
        return dict(contexts=deepcopy(job['repair']['contexts']), needs_input=[],
                    warnings=['Réparation : météo et conseils repris du plan précédent, sans actualisation.'])

    async def context(self, job_id: str) -> dict:
        async with self.model_lock:
            job = await self.store.get(job_id)
            if not job or job['status'] not in ('queued', 'running') or job['phase'] == 'context_done':
                return job
            job = await self.store.update(job_id, {'status': 'running', 'phase': 'context'})
            trace = deepcopy(job['trace'])
            await self.progress(job_id, 'context', 'running')
            async def persist_trace():
                await self.store.update(job_id, {'trace': deepcopy(trace)}, allowed_statuses=('running',))
            try:
                request = PlannerRequest.model_validate(job['request'])
                agent = BoundedAgent('context', self.llm, self.settings.AI_ENABLED, self.settings.PLANNER_COMPACT_PROMPTS)
                result, explanation, warnings = await agent.run(job['request'], 'collect_context',
                    lambda query: self.repair_context(job, job_id) if job.get('repair') else self.collect_context(request, query, job_id, trace), trace, on_trace=persist_trace)
                status = 'needs_input' if result['needs_input'] else 'running'
                await self.progress(job_id, 'context', 'completed')
                return await self.store.update(job_id, dict(status=status, phase='context_done',
                    context=result['contexts'], needs_input=result['needs_input'], trace=trace,
                    warnings=list(dict.fromkeys(result['warnings'] + warnings)), context_explanation=explanation),
                    allowed_statuses=('queued', 'running'))
            except Exception:
                logger.exception('Context stage failed for %s', job_id)
                await self.progress(job_id, 'context', 'failed')
                return await self.store.update(job_id, dict(status='failed', trace=trace,
                    error='Échec de la préparation du contexte. Consultez le journal serveur puis relancez.'),
                    allowed_statuses=('queued', 'running'))

    async def planning(self, job_id: str) -> dict:
        async with self.model_lock:
            job = await self.store.get(job_id)
            if not job or job['status'] != 'running' or job['phase'] != 'context_done':
                return job
            trace, warnings = deepcopy(job['trace']), list(job.get('warnings', []))
            await self.store.update(job_id, {'phase': 'planning'})
            await self.progress(job_id, 'planning', 'running')
            async def persist_trace():
                await self.store.update(job_id, {'trace': deepcopy(trace)}, allowed_statuses=('running',))
            try:
                request = PlannerRequest.model_validate(job['request'])
                contexts = job['context']
                snapshot = job.get('catalog') or get_catalog('demo')
                provider = SnapshotProvider(snapshot)
                unique_sources = {s['id']: s for c in contexts for s in c.get('sources', [])}

                async def calculate(_query):
                    visual_scores = None
                    if self.settings.AI_ENABLED:
                        await self.progress(job_id, 'vision', 'running')
                        try:
                            if self.visual is None:
                                from ai.vision.planner_visual import VisualScorer
                                self.visual = VisualScorer()
                            with measure(trace, 'clip'):
                                garments = await asyncio.to_thread(provider.get_garments)
                                visual_scores = await asyncio.to_thread(self.visual.score_outfits, garments,
                                    provider.get_outfits(), [dict(e.model_dump(mode='json'), preferred_styles=request.preferred_styles)
                                                    for e in request.events])
                            trace.append(dict(agent='planning', event='vision', model='openai/clip-vit-base-patch32',
                                              scored_events=len(visual_scores)))
                            await persist_trace()
                            await self.progress(job_id, 'vision', 'completed')
                        except Exception as error:
                            logger.warning('CLIP unavailable: %s', type(error).__name__)
                            warnings.append('CLIP indisponible : score visuel absent, autres critères renormalisés sur 100.')
                            await self.progress(job_id, 'vision', 'unavailable')
                    else:
                        warnings.append('CLIP et RAG désactivés : calcul métier seul, sans traitement de photos.')
                        await self.progress(job_id, 'vision', 'skipped')
                    await self.progress(job_id, 'optimization', 'running')
                    with measure(trace, 'optimization'):
                        calculated = await asyncio.to_thread(plan, request, contexts, visual_scores,
                            wardrobe_provider=provider, outfit_provider=provider, repair=job.get('repair'))
                    if calculated.get('plan_b'):
                        warnings.append('Valise Plan B : deux simulations manuelles, couverture limitée aux scénarios listés et aux plages de confort annotées. RAG et CLIP restent liés aux occasions et styles des activités, sans prévision météo apprise.')
                        trace.append(dict(agent='planning', event='robust_packing', scenario_count=3,
                            covered_pairs=calculated['plan_b']['covered_pairs'], total_pairs=calculated['plan_b']['total_pairs'],
                            source='manual_simulations', solver_status=calculated['solver']['status']))
                        await persist_trace()
                    await self.progress(job_id, 'optimization', 'completed')
                    return calculated

                tool = {'event': 'rank_outfits', 'week': 'schedule_week', 'packing': 'optimize_packing'}[request.mode]
                agent = BoundedAgent('planning', self.llm, self.settings.AI_ENABLED, self.settings.PLANNER_COMPACT_PROMPTS)
                result, explanation, agent_warnings = await agent.run(job['request'], tool, calculate, trace,
                                                                     sources=list(unique_sources.values()), on_trace=persist_trace)
                result.update(explanation=explanation, contexts=contexts,
                              warnings=list(dict.fromkeys(warnings + agent_warnings)), demo=bool(snapshot.get('demo', True)))
                await self.progress(job_id, 'planning', 'completed')
                return await self.store.update(job_id, dict(status='completed', phase='done', result=result, trace=trace),
                                               allowed_statuses=('running',))
            except Exception:
                logger.exception('Planning stage failed for %s', job_id)
                await self.progress(job_id, 'planning', 'failed')
                return await self.store.update(job_id, dict(status='failed', trace=trace,
                    error='Échec du calcul de planification. Consultez le journal serveur puis relancez.'),
                    allowed_statuses=('running',))
