from datetime import date, timedelta

import httpx
import pytest

from backend.app.planner.schemas import PlannerEvent
from backend.app.planner.weather import WeatherNeedsInput, WeatherService


def event(**fields):
    return PlannerEvent(id='e0', title='Cours', date=date.today(), city='Tunis', occasion='university', **fields)


async def test_manual_weather_never_calls_network(monkeypatch):
    def network(*args, **kwargs):
        raise AssertionError('Manual weather must not call a service')
    monkeypatch.setattr(httpx, 'AsyncClient', network)
    actual = await WeatherService().for_event(event(manual_weather=dict(temperature_c=23, rain_probability=50, wind_kph=10)))
    assert actual['source'] == 'manual' and actual['temperature_c'] == 23


def transport(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handler)))


async def test_forecast_uses_event_date_and_daily_timezone(monkeypatch):
    calls = []
    def handler(request):
        calls.append(request)
        if 'geocoding' in request.url.host:
            return httpx.Response(200, json={'results': [dict(name='Tunis', country_code='TN', latitude=36.8, longitude=10.2, timezone='Africa/Tunis')]})
        return httpx.Response(200, json={'daily': dict(apparent_temperature_max=[24], precipitation_probability_max=[12], wind_speed_10m_max=[20])})
    transport(monkeypatch, handler)
    actual = await WeatherService().for_event(event())
    assert actual['source'] == 'open-meteo' and actual['temperature_c'] == 24
    assert calls[1].url.params['timezone'] == 'Africa/Tunis'
    assert calls[1].url.params['start_date'] == date.today().isoformat()


async def test_network_failure_requires_manual_weather(monkeypatch):
    transport(monkeypatch, lambda request: httpx.Response(503))
    with pytest.raises(WeatherNeedsInput, match='manuelle'):
        await WeatherService().for_event(event())


async def test_date_outside_forecast_horizon_is_not_fabricated(monkeypatch):
    def handler(request):
        assert 'geocoding' in request.url.host
        return httpx.Response(200, json={'results': [dict(name='Tunis', country_code='TN', latitude=36.8, longitude=10.2, timezone='Africa/Tunis')]})
    transport(monkeypatch, handler)
    item = event().model_copy(update={'date': date.today() + timedelta(days=30)})
    with pytest.raises(WeatherNeedsInput, match='16 jours'):
        await WeatherService().for_event(item)
