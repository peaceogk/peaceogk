"""
Busca os números do perfil na API GraphQL do GitHub e guarda em assets/data.json.

Precisa da variável GITHUB_TOKEN (o GitHub Action já fornece).
Sem token, ou se a API falhar, usa o último data.json salvo.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timezone

from svgkit import ASSETS

DATA_FILE = ASSETS / "data.json"
API = "https://api.github.com/graphql"

OVERVIEW = """
query($login: String!, $after: String) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    contributionsCollection {
      contributionYears
      contributionCalendar { totalContributions }
    }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, first: 100, after: $after) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount }
    }
  }
}
"""

CALENDAR = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def _query(token: str, query: str, variables: dict) -> dict:
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Authorization": f"bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "peaceogk-profile-readme",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    if not data.get("data", {}).get("user"):
        raise RuntimeError("usuário não encontrado")
    return data["data"]["user"]


def _fetch(login: str, token: str) -> dict:
    stars, after, first = 0, None, None
    while True:
        user = _query(token, OVERVIEW, {"login": login, "after": after})
        first = first or user
        repos = user["repositories"]
        stars += sum(n["stargazerCount"] for n in repos["nodes"])
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]

    now = datetime.now(timezone.utc)
    days: dict[str, int] = {}
    for year in sorted(first["contributionsCollection"]["contributionYears"]):
        start = f"{year}-01-01T00:00:00Z"
        end = (now.strftime("%Y-%m-%dT%H:%M:%SZ") if year >= now.year
               else f"{year}-12-31T23:59:59Z")
        user = _query(token, CALENDAR, {"login": login, "from": start, "to": end})
        for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]

    return {
        "user": login,
        "fetched_at": now.strftime("%Y-%m-%d %H:%M UTC"),
        "created_at": first["createdAt"][:10],
        "repos": first["repositories"]["totalCount"],
        "stars": stars,
        "followers": first["followers"]["totalCount"],
        "contributions_last_year":
            first["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "days": dict(sorted(days.items())),
    }


def load(login: str) -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        try:
            data = _fetch(login, token)
            DATA_FILE.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
            print(f"· números atualizados: {data['repos']} repos, {data['stars']} stars, "
                  f"{data['followers']} followers, {data['contributions_last_year']} contribuições/ano")
            return data
        except Exception as exc:  # noqa: BLE001 - qualquer falha cai no cache
            print(f"! não consegui buscar os números ({exc}); usando o cache")
    else:
        print("· sem GITHUB_TOKEN: usando o cache assets/data.json")
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return {}
