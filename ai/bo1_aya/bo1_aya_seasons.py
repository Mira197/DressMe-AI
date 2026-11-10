"""BO1 season sets, encoded in the existing nullable scalar without migrating data."""
from typing import Literal, get_args

SeasonValue = Literal[
    'spring', 'summer', 'autumn', 'winter', 'all_seasons',
    'spring+summer', 'spring+autumn', 'spring+winter', 'summer+autumn', 'summer+winter', 'autumn+winter',
    'spring+summer+autumn', 'spring+summer+winter', 'spring+autumn+winter', 'summer+autumn+winter',
]
SEASON_VALUES = get_args(SeasonValue)
SEASONS = ('spring', 'summer', 'autumn', 'winter')

def season_members(value: str | None) -> frozenset[str]:
    if value == 'all_seasons':
        return frozenset(SEASONS)
    return frozenset(value.split('+')) if value in SEASON_VALUES else frozenset()

def season_matches(value: str | None, requested: str) -> bool:
    wanted = season_members(requested)
    return bool(wanted) and wanted.issubset(season_members(value))

def season_label(value: str | None) -> str:
    if value == 'all_seasons':
        return 'All Seasons'
    return ' + '.join(part.title() for part in SEASONS if part in season_members(value)) or 'Unknown'
