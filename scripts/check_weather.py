"""Check the real Open-Meteo path or its explicit manual-input fallback."""
import argparse
import asyncio
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

from backend.app.planner.schemas import PlannerEvent
from backend.app.planner.weather import WeatherNeedsInput, WeatherService


async def check(args):
    event = PlannerEvent(id='weather-check', title='Contrôle météo', city=args.city,
                         date=args.date, occasion='university')
    report = dict(measured_at=datetime.now(timezone.utc).isoformat(), city=args.city, date=args.date)
    try:
        report.update(status='ready', weather=await WeatherService().for_event(event))
    except WeatherNeedsInput as error:
        report.update(status='needs_input', reason=str(error),
                      cause=type(error.__cause__).__name__ if error.__cause__ else None)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--city', default='Tunis')
    parser.add_argument('--date', default=(date.today() + timedelta(days=1)).isoformat())
    parser.add_argument('--output', type=Path, default=Path('artifacts/weather_check.json'))
    asyncio.run(check(parser.parse_args()))
