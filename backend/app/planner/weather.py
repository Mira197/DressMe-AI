"""Weather is observed/forecast or explicitly user supplied, never fabricated."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx


class WeatherNeedsInput(ValueError):
    pass


class WeatherService:
    async def for_event(self, event) -> dict:
        if event.manual_weather is not None:
            return {**event.manual_weather.model_dump(), 'source': 'manual',
                    'date': event.date.isoformat(), 'city': event.city}
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get('https://geocoding-api.open-meteo.com/v1/search',
                                            params={'name': event.city, 'count': 5, 'language': 'fr', 'format': 'json'})
                response.raise_for_status()
                places = response.json().get('results', [])
                if not places:
                    raise WeatherNeedsInput(f'Ville « {event.city} » introuvable. Précisez la ville ou saisissez la météo.')
                # Prefer exact city names; ambiguous countries must be resolved by
                # the user rather than silently choosing the largest population.
                exact = [p for p in places if p['name'].casefold() == event.city.casefold()]
                choices = exact or places
                if len({p.get('country_code') for p in choices}) > 1:
                    raise WeatherNeedsInput('Ville ambiguë : précisez la météo manuellement pour cette destination.')
                place = choices[0]
                timezone = place.get('timezone', 'UTC')
                today = datetime.now(ZoneInfo(timezone)).date()
                if not 0 <= (event.date - today).days <= 15:
                    raise WeatherNeedsInput('Date hors des 16 jours de prévisions. Saisissez une météo manuelle.')
                response = await client.get('https://api.open-meteo.com/v1/forecast', params={
                    'latitude': place['latitude'], 'longitude': place['longitude'], 'timezone': timezone,
                    'daily': 'apparent_temperature_max,precipitation_probability_max,wind_speed_10m_max',
                    'start_date': event.date.isoformat(), 'end_date': event.date.isoformat(),
                })
                response.raise_for_status()
                daily = response.json()['daily']
                values = [daily[key][0] for key in ('apparent_temperature_max', 'precipitation_probability_max', 'wind_speed_10m_max')]
                if any(value is None for value in values):
                    raise WeatherNeedsInput('Prévisions incomplètes. Saisissez une météo manuelle.')
                return dict(temperature_c=values[0], rain_probability=values[1], wind_kph=values[2],
                            source='open-meteo', date=event.date.isoformat(), city=place['name'], timezone=timezone,
                            description='Maximum journalier de température ressentie, pluie et vent.',
                            retrieved_at=datetime.now().astimezone().isoformat())
        except WeatherNeedsInput:
            raise
        except (httpx.HTTPError, KeyError, ValueError, IndexError) as error:
            raise WeatherNeedsInput('Météo indisponible. Saisissez une météo manuelle et relancez la demande.') from error
