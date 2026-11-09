"""Non-overlapping treatment timers. LLM attempts are recorded by the agent."""
from contextlib import contextmanager
from time import perf_counter


@contextmanager
def measure(trace, component):
    started = perf_counter()
    status = 'completed'
    try:
        yield
    except BaseException:
        status = 'failed'
        raise
    finally:
        if trace is not None:
            trace.append(dict(event='timing', component=component, status=status,
                              latency_seconds=round(perf_counter() - started, 6)))


def treatment_times(trace):
    totals = {}
    for entry in trace:
        component = 'llm' if entry.get('event') == 'llm_attempt' else entry.get('component') if entry.get('event') == 'timing' else None
        if component:
            totals[component] = round(totals.get(component, 0) + entry.get('latency_seconds', 0), 6)
    return totals
