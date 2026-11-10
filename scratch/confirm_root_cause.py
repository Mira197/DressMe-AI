"""Confirm root cause: season field values in V3 vs retrieval filter logic."""
import os, sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv(".env.bo2")
load_dotenv(".env")

from qdrant_client import QdrantClient
from qdrant_client import models as qm

QDRANT_URL = os.environ["QDRANT_URL"]
QDRANT_API_KEY = os.environ["QDRANT_API_KEY"]
V3 = "dressme_garments_pilot_v3_bo2"
V2 = "dressme_garments_pilot_v2_bo2"

client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=60)

def fetch_all(col):
    all_p = {}
    offset = None
    while True:
        results, offset = client.scroll(col, limit=250, offset=offset,
                                        with_payload=True, with_vectors=False)
        for p in results:
            all_p[int(p.id)] = p.payload
        if offset is None:
            break
    return all_p

print("=" * 60)
print("ROOT CAUSE CONFIRMATION")
print("=" * 60)

v3 = fetch_all(V3)
v2 = fetch_all(V2)

# Season in V3
v3_seasons = Counter(p.get("season") for p in v3.values())
print(f"\nV3 season field values ({len(v3_seasons)} unique):")
for s, n in v3_seasons.most_common():
    print(f"  {s!r}: {n}")

# Season in V2
v2_seasons = Counter(p.get("season") for p in v2.values())
print(f"\nV2 season field values ({len(v2_seasons)} unique):")
for s, n in v2_seasons.most_common():
    print(f"  {s!r}: {n}")

# Profile season
from ai.stylist_bo2.recommender_bo2 import load_profile_bo2
profile = load_profile_bo2()
print(f"\nProfile season: {profile.current_season!r}")
print(f"Profile gender: {profile.gender!r}")

# What filter gets built
# In _build_qdrant_filter: 
#   if season and season != "All season": filter by season
# Profile says "Fall" → filter season="Fall" (case-sensitive MatchValue)
# V3 has: 'All season'=632, 'Fall/Winter'=306, 'Spring/Summer'=61, 'Fall'=1
# → Only 1 garment matches "Fall" → 0 tops with gender=Women match

print("\n" + "=" * 60)
print("HOW MANY V3 TOPS MATCH season='Fall' + gender='Women'")
print("=" * 60)

def count_matching(col_data, category, gender, season):
    return sum(
        1 for p in col_data.values()
        if p.get("category") == category
        and (gender is None or p.get("gender") == gender)
        and (season is None or season == "All season" or p.get("season") == season)
        and not p.get("is_clearly_children_garment")
    )

for season_val in ["Fall", "All season", None]:
    n = count_matching(v3, "tops", "Women", season_val)
    print(f"  tops+Women+season={season_val!r}: {n} garments")

print()
for season_val in ["Fall", "All season", None]:
    n = count_matching(v3, "tops", "Women", season_val)
    n2 = count_matching(v2, "tops", "Women", season_val)
    print(f"  tops+Women+season={season_val!r}: V3={n}, V2={n2}")

# Check 'seasons' (list field) vs 'season' (string field)
print("\n" + "=" * 60)
print("'season' (string) vs 'seasons' (list) field comparison in V3")
print("=" * 60)
has_seasons_list = sum(1 for p in v3.values() if isinstance(p.get("seasons"), list))
has_season_str = sum(1 for p in v3.values() if p.get("season") is not None)
print(f"  'season' (string) present: {has_season_str}/1000")
print(f"  'seasons' (list) present: {has_seasons_list}/1000")

# Sample seasons list values
seasons_list_vals = Counter()
for p in v3.values():
    s = p.get("seasons")
    if isinstance(s, list):
        for sv in s:
            seasons_list_vals[sv] += 1
print(f"\n  'seasons' list values: {dict(seasons_list_vals.most_common())}")

print("\n" + "=" * 60)
print("CONFIRM: Does gender filter match 'Women' correctly in V3?")
print("=" * 60)
tops_gender = Counter(p.get("gender") for p in v3.values() if p.get("category") == "tops")
print(f"V3 tops by gender: {dict(tops_gender)}")

# The MatchValue filter is EXACT case-sensitive match
# So gender='Women' in filter must match exactly
women_tops = [p for p in v3.values()
              if p.get("category") == "tops"
              and p.get("gender") == "Women"
              and not p.get("is_clearly_children_garment")]
print(f"V3 tops + gender=='Women' + not children: {len(women_tops)}")

# With season filter season='Fall'
women_tops_fall = [p for p in women_tops if p.get("season") == "Fall"]
print(f"V3 tops + gender=='Women' + not children + season=='Fall': {len(women_tops_fall)}")

# With 'seasons' list filter: Fall in seasons
women_tops_fall_in_list = [p for p in women_tops if "Fall" in (p.get("seasons") or [])]
print(f"V3 tops + gender=='Women' + not children + 'Fall' in seasons[]: {len(women_tops_fall_in_list)}")

