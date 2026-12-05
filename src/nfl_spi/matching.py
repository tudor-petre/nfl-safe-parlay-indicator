"""Map Polymarket props to Statz players by name + team. Pure functions, no I/O.

Ported from the NBA app (src/spi/matching.py). Order tried for each (player name, Polymarket team):
1. exact normalized name on the prop's team roster
2. alias (known nickname) on the prop's team roster
3. same last name, one first name a prefix of the other ("Josh" / "Joshua"), unique on that roster
4. exact normalized name on another slate team's roster  -> team_mismatch
5. exact normalized name among Statz search results       -> team_mismatch if his team differs
Otherwise the prop is unmatched, with the reason.

A team's roster is every player on any of its Statz grids. Statz leaves out players with fewer than
5 games for the team, so a newly signed or little-used player can be missing from every grid.
"""

import re
import unicodedata
from collections.abc import Iterable

from nfl_spi.models import Match, Prop, StatzPlayer, TeamGrid, Unmatched

SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}
# Nicknames that aren't a first-name prefix; both sides are mapped, so direction doesn't matter.
ALIASES: dict[str, str] = {}


def _base(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[.'’`]", "", s)
    s = re.sub(r"[^a-z]+", " ", s)
    return " ".join(w for w in s.split() if w not in SUFFIXES)


def normalize(name: str) -> str:
    """'C.J. Stroud' -> 'cj stroud', 'Marvin Harrison Jr.' -> 'marvin harrison', "Ja'Marr" -> 'jamarr'."""
    key = _base(name)
    return ALIASES.get(key, key)


def rosters_from_grids(grids: Iterable[TeamGrid]) -> tuple[dict[str, list[StatzPlayer]], dict[str, int]]:
    """(team -> players on any of its grids, team -> most players Statz hid from one of its grids)."""
    rosters: dict[str, dict[str, StatzPlayer]] = {}
    hidden: dict[str, int] = {}
    for g in grids:
        rosters.setdefault(g.team, {}).update({p.slug: p for p in g.roster()})
        hidden[g.team] = max(hidden.get(g.team, 0), g.hidden)
    return {t: list(r.values()) for t, r in rosters.items()}, hidden


def _prefix_match(name: str, roster: list[StatzPlayer]) -> list[StatzPlayer]:
    first, _, last = normalize(name).partition(" ")
    out = []
    for p in roster:
        pf, _, pl = normalize(p.name).partition(" ")
        if pl == last and pf != first and (pf.startswith(first) or first.startswith(pf)):
            out.append(p)
    return out


def resolve(name: str, team: str, rosters: dict[str, list[StatzPlayer]],
            searched: list[StatzPlayer] | None = None, hidden: int = 0) -> tuple[StatzPlayer | None, str]:
    """Returns (player, method) or (None, reason). `hidden` = players Statz left off this team's grids."""
    key = normalize(name)
    roster = rosters.get(team, [])
    hits = [p for p in roster if normalize(p.name) == key]
    if len(hits) == 1:
        return hits[0], "exact" if _base(name) == _base(hits[0].name) else "alias"
    if len(hits) > 1:
        return None, f"ambiguous on {team}: {[p.name for p in hits]}"
    hits = _prefix_match(name, roster)
    if len(hits) == 1:
        return hits[0], "first-name prefix"
    if len(hits) > 1:
        return None, f"ambiguous nickname on {team}: {[p.name for p in hits]}"
    hits = [p for t, r in rosters.items() if t != team for p in r if normalize(p.name) == key]
    if len(hits) == 1:
        return hits[0], "other team"
    hits = [p for p in (searched or []) if normalize(p.name) == key]
    if len(hits) == 1:
        return hits[0], "search"
    if len(hits) > 1:  # same name on several teams: trust the one on the prop's team only
        same = [p for p in hits if p.team == team]
        return (same[0], "search") if len(same) == 1 else (None, f"ambiguous in search: {[(p.name, p.team) for p in hits]}")
    where = f"{team} roster" + (" or Statz search" if searched is not None else "")
    reason = f"no Statz player named {name!r} on the {where}"
    if hidden:
        reason += f"; Statz hides {hidden} {team} player(s) with fewer than 5 games for the team"
    return None, reason


def needs_search(props: Iterable[Prop], rosters: dict[str, list[StatzPlayer]]) -> list[str]:
    """Player names the rosters can't resolve; look these up with Statz search."""
    return list(dict.fromkeys(p.player_name for p in props if resolve(p.player_name, p.team, rosters)[0] is None))


def match_props(props: Iterable[Prop], rosters: dict[str, list[StatzPlayer]],
                searched: dict[str, list[StatzPlayer]] | None = None,
                hidden: dict[str, int] | None = None) -> tuple[list[Match], list[Unmatched]]:
    matched, unmatched = [], []
    for prop in props:
        player, how = resolve(prop.player_name, prop.team, rosters,
                              (searched or {}).get(prop.player_name) if searched is not None else None,
                              (hidden or {}).get(prop.team, 0))
        if player is None:
            unmatched.append(Unmatched(prop=prop, reason=how))
        else:
            matched.append(Match(prop=prop, player=player, method=how, team_mismatch=player.team != prop.team))
    return matched, unmatched
