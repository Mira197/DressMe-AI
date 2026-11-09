from collections import Counter
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Style = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Occasion = Literal["university", "work", "casual", "dinner", "formal", "outdoor",
                   "eid", "ramadan", "wedding", "henna", "graduation", "sport", "beach"]


class ManualWeather(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    temperature_c: float = Field(ge=-60, le=60)
    rain_probability: float = Field(ge=0, le=100)
    wind_kph: float = Field(ge=0, le=250)


class PlannerEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Identifier
    title: ShortText
    date: date
    city: ShortText
    occasion: Occasion
    outdoor: bool = False
    manual_weather: ManualWeather | None = None


class PackingScenario(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: Identifier
    label: ShortText
    weather_by_event: dict[Identifier, ManualWeather] = Field(min_length=1, max_length=14)


class PlannerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["event", "week", "packing"]
    catalog_id: Literal['demo', 'products', 'partners'] = 'demo'
    events: list[PlannerEvent] = Field(min_length=1, max_length=14)
    preferred_styles: list[Style] = Field(default_factory=list, max_length=8)
    excluded_item_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    max_pieces: int = Field(default=8, ge=1, le=100, strict=True)
    packing_scenarios: list[PackingScenario] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def validate_calendar(self):
        if self.mode == "event" and len(self.events) != 1:
            raise ValueError("Le mode événement exige exactement une activité.")
        ids = [event.id for event in self.events]
        if len(ids) != len(set(ids)):
            raise ValueError("Les identifiants des activités doivent être uniques.")
        dates = [event.date for event in self.events]
        if (max(dates) - min(dates)).days > 6:
            raise ValueError("La période doit couvrir sept jours au maximum, inclusivement.")
        if max(Counter(dates).values()) > 2:
            raise ValueError("Deux activités au maximum sont acceptées par jour.")
        if len(self.excluded_item_ids) != len(set(self.excluded_item_ids)):
            raise ValueError("Les vêtements exclus doivent avoir des identifiants uniques.")
        if self.packing_scenarios:
            if self.mode != 'packing' or len(self.packing_scenarios) != 2:
                raise ValueError('Valise Plan B exige le mode valise et exactement deux simulations en plus du scénario principal.')
            scenario_ids = [s.id for s in self.packing_scenarios]
            if len(set(scenario_ids)) != len(scenario_ids) or 'primary' in scenario_ids:
                raise ValueError('Identifiants de scénarios uniques requis ; primary est réservé.')
            if any(set(s.weather_by_event) != set(ids) for s in self.packing_scenarios):
                raise ValueError('Chaque simulation doit contenir une météo pour chaque activité, sans identifiant supplémentaire.')
        return self
