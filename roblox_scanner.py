import aiohttp
import asyncio
import datetime
import logging
import re
from typing import List, Dict, Any, Optional

logger = logging.getLogger("gobig.scanner")

DISCORD_INVITE_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:discord\.gg/(?:invite/)?|discord(?:app)?\.com/invite/)([a-zA-Z0-9_-]+)",
    re.IGNORECASE,
)

SEARCH_KEYWORDS = [
    "simulator", "tycoon", "obby", "rng", "anime", "brainrot",
    "horror", "tower defense", "pets", "battlegrounds", "survival",
    "steal", "grow", "dig", "fish", "forge", "slap"
]


def extract_discord_url(text: str) -> Optional[str]:
    match = DISCORD_INVITE_RE.search(text or "")
    if not match:
        return None
    return f"https://discord.gg/{match.group(1).rstrip('.,!?;:')}"


def _extract_social_discord_url(social_links: Any) -> Optional[str]:
    if isinstance(social_links, dict):
        social_links = social_links.get("data", [])
    if not isinstance(social_links, list):
        return None

    for item in social_links:
        if not isinstance(item, dict):
            continue
        url = item.get("url") or item.get("link")
        if not isinstance(url, str):
            continue

        link_type = str(item.get("type") or item.get("name") or "").casefold()
        invite_url = extract_discord_url(url)
        if invite_url:
            return invite_url
        if "discord" not in link_type:
            continue

        candidate = url.strip().rstrip(".,!?;:)")
        if candidate.startswith("discord.gg/"):
            candidate = f"https://{candidate}"
        if re.match(
            r"^https://(?:www\.)?(?:discord\.com|discordapp\.com|discord\.gg)/",
            candidate,
            re.IGNORECASE,
        ):
            return candidate
    return None


def parse_iso_date(iso_str: str) -> Optional[datetime.datetime]:
    if not iso_str:
        return None
    try:
        clean = iso_str.replace("Z", "+00:00")
        return datetime.datetime.fromisoformat(clean)
    except Exception:
        return None


def compute_discovery_score(
    playing: int,
    visits: int,
    upvotes: int,
    downvotes: int,
    favorites: int,
    age_days: int,
    trend_pct: float = 0.0,
) -> Dict[str, Any]:
    total_votes = upvotes + downvotes
    like_ratio = (upvotes / total_votes * 100.0) if total_votes > 0 else 80.0

    score = 35

    # Active CCU strength
    if playing >= 1000:
        score += 24
    elif playing >= 500:
        score += 20
    elif playing >= 200:
        score += 14
    elif playing >= 75:
        score += 9
    elif playing >= 25:
        score += 4

    # High CCU relative to low visits (GoBig sweet spot: <250K visits, 500+ CCU)
    if visits < 250_000 and playing >= 500:
        score += 18
    elif visits < 500_000 and playing >= 200:
        score += 12
    elif visits < 1_000_000 and playing >= 100:
        score += 7

    # Freshness bonus
    if age_days <= 14:
        score += 10
    elif age_days <= 45:
        score += 6
    elif age_days <= 120:
        score += 2

    # Rating & engagement bonus
    if like_ratio >= 90.0 and total_votes >= 10:
        score += 8
    elif like_ratio >= 80.0 and total_votes >= 10:
        score += 5
    elif like_ratio < 65.0 and total_votes >= 20:
        score -= 12

    if favorites >= 500:
        score += 4
    elif favorites >= 100:
        score += 2

    # Growth surge bonus
    if trend_pct >= 50.0:
        score += 8
    elif trend_pct >= 20.0:
        score += 4
    elif trend_pct <= -35.0:
        score -= 15

    score = max(1, min(99, score))
    sp_reward = max(5, min(25, round(score / 5.5)))

    # Milestone probability estimate
    if playing >= 500:
        prob_1k = min(75, 42 + int(score * 0.25))
    elif playing >= 300:
        prob_1k = min(55, 25 + int(score * 0.2))
    elif playing >= 100:
        prob_1k = min(30, 10 + int(score * 0.15))
    else:
        prob_1k = max(5, int(score * 0.12))

    return {
        "score": score,
        "sp_reward": sp_reward,
        "like_ratio": round(like_ratio, 2),
        "prob_1k": prob_1k,
    }


def classify_channels(game: Dict[str, Any], age_days: int, trend_pct: float) -> List[str]:
    playing = game.get("playing", 0)
    visits = game.get("visits", 0)
    score = game.get("score", 0)

    # Quality filter: skip dead/0-CCU or declining games
    if playing < 25 or score < 48:
        return []
    if trend_pct <= -40.0:
        return []

    targets: List[str] = []

    # General high-potential games feed
    if score >= 55 and playing >= 40:
        targets.append("games")

    # Newly released discoveries (created within last 21 days)
    if age_days <= 21 and playing >= 30 and visits <= 2_000_000:
        targets.append("new-games")

    # Rising / surging games (strong CCU-to-visits ratio or GoBig sweet spot)
    if (visits < 250_000 and playing >= 250) or (playing >= 150 and trend_pct >= 20.0) or (visits < 500_000 and playing >= 400):
        targets.append("rising-games")

    return targets


class RobloxScanner:
    def __init__(self) -> None:
        self._kw_index = 0

    async def _fetch_json(
        self, session: aiohttp.ClientSession, url: str, params: Optional[Dict[str, Any]] = None
    ) -> Optional[Any]:
        try:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    return await resp.json()
                logger.debug("HTTP %s from %s", resp.status, url)
        except Exception as exc:
            logger.debug("Request error for %s: %s", url, exc)
        return None

    async def discover_universe_ids(self, session: aiohttp.ClientSession) -> List[int]:
        universe_ids: List[int] = []
        seen = set()

        # Rotate 3 search keywords per 5-minute scan to stay fast and avoid rate limits
        batch = []
        for _ in range(3):
            batch.append(SEARCH_KEYWORDS[self._kw_index % len(SEARCH_KEYWORDS)])
            self._kw_index += 1

        for kw in batch:
            data = await self._fetch_json(
                session,
                "https://apis.roblox.com/search-api/omni-search",
                params={"searchQuery": kw, "pageType": "all", "sessionId": f"gobig-{kw}"},
            )
            if not data or not isinstance(data, dict):
                continue

            for group in data.get("searchResults", []):
                for item in group.get("contents", []):
                    uid = item.get("universeId")
                    if isinstance(uid, int) and uid not in seen:
                        seen.add(uid)
                        universe_ids.append(uid)

        return universe_ids[:60]

    async def fetch_universe_details(
        self, session: aiohttp.ClientSession, universe_ids: List[int]
    ) -> List[Dict[str, Any]]:
        if not universe_ids:
            return []

        ids_str = ",".join(str(u) for u in universe_ids[:50])

        details_task = self._fetch_json(
            session, "https://games.roblox.com/v1/games", params={"universeIds": ids_str}
        )
        votes_task = self._fetch_json(
            session, "https://games.roblox.com/v1/games/votes", params={"universeIds": ids_str}
        )
        thumbs_task = self._fetch_json(
            session,
            "https://thumbnails.roblox.com/v1/games/multiget/thumbnails",
            params={"universeIds": ids_str, "countPerUniverse": 1, "defaults": "true", "size": "768x432", "format": "Png"},
        )

        details_data, votes_data, thumbs_data = await asyncio.gather(details_task, votes_task, thumbs_task)

        social_semaphore = asyncio.Semaphore(8)

        async def get_discord_url(game: Dict[str, Any]) -> Optional[str]:
            url = extract_discord_url(game.get("description") or "")
            if url:
                return url
            url = _extract_social_discord_url(game.get("socialLinks"))
            if url:
                return url

            universe_id = game.get("id")
            if not universe_id:
                return None
            async with social_semaphore:
                social_data = await self._fetch_json(
                    session,
                    f"https://games.roblox.com/v1/games/{universe_id}/social-links",
                )
            return _extract_social_discord_url(social_data)

        votes_map: Dict[int, Dict[str, int]] = {}
        if votes_data and isinstance(votes_data, dict):
            for v in votes_data.get("data", []):
                votes_map[v["id"]] = {
                    "upvotes": v.get("upVotes", 0),
                    "downvotes": v.get("downVotes", 0),
                }

        thumbs_map: Dict[int, str] = {}
        if thumbs_data and isinstance(thumbs_data, dict):
            for entry in thumbs_data.get("data", []):
                uid = entry.get("universeId")
                items = entry.get("thumbnails", [])
                if uid and items and items[0].get("imageUrl"):
                    thumbs_map[uid] = items[0]["imageUrl"]

        results: List[Dict[str, Any]] = []
        if not details_data or not isinstance(details_data, dict):
            return results

        game_details = [
            game for game in details_data.get("data", [])
            if isinstance(game, dict) and game.get("id")
        ]
        discord_urls = await asyncio.gather(
            *(get_discord_url(game) for game in game_details)
        )
        discord_map = {
            game["id"]: discord_url
            for game, discord_url in zip(game_details, discord_urls)
            if discord_url
        }

        now = datetime.datetime.now(datetime.timezone.utc)

        for g in game_details:
            uid = g.get("id")

            playing = int(g.get("playing", 0))
            visits = int(g.get("visits", 0))
            favorites = int(g.get("favoritedCount", 0))
            desc = g.get("description") or ""
            created_raw = g.get("created") or ""
            updated_raw = g.get("updated") or ""

            created_dt = parse_iso_date(created_raw)
            age_days = max(0, (now - created_dt).days) if created_dt else 30

            vote_info = votes_map.get(uid, {"upvotes": 0, "downvotes": 0})
            upvotes = vote_info["upvotes"]
            downvotes = vote_info["downvotes"]

            discord_url = discord_map.get(uid)

            scoring = compute_discovery_score(
                playing=playing,
                visits=visits,
                upvotes=upvotes,
                downvotes=downvotes,
                favorites=favorites,
                age_days=age_days,
            )

            creator = g.get("creator") or {}
            results.append({
                "universe_id": uid,
                "root_place_id": g.get("rootPlaceId", 0),
                "name": g.get("name") or "Untitled Game",
                "description": desc,
                "creator_name": creator.get("name") or "Unknown",
                "creator_type": creator.get("type") or "User",
                "creator_id": creator.get("id") or 0,
                "genre": g.get("genre") or "All",
                "created_at": created_raw,
                "updated_at": updated_raw,
                "age_days": age_days,
                "visits": visits,
                "playing": playing,
                "favorites": favorites,
                "upvotes": upvotes,
                "downvotes": downvotes,
                "score": scoring["score"],
                "sp_reward": scoring["sp_reward"],
                "like_ratio": scoring["like_ratio"],
                "prob_1k": scoring["prob_1k"],
                "discord_url": discord_url,
                "thumbnail_url": thumbs_map.get(uid),
            })

        return results
