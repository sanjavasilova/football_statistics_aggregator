from typing import Dict, Optional, List, Tuple
import aiohttp
import asyncio
import logging
from datetime import datetime, timedelta
from ..base import DataSource
from ...core.config import settings
import time
import requests
from multiprocessing import Pool, cpu_count
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
import sys
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from contextlib import contextmanager



logger = logging.getLogger(__name__)


def normalize_external_match_standalone(match_data):
    match, league, provider = match_data
    try:
        if provider == "football-data.org":

            status = match.get("status", "SCHEDULED")
            full_time = match.get("score", {}).get("fullTime", {})
            home_score = full_time.get("homeTeam") or 0
            away_score = full_time.get("awayTeam") or 0
            return {
                "id": str(match.get("id")),
                "sport": "Football",
                "league": league,
                "leagueId": league,
                "matchday": match.get("matchday"),
                "homeTeam": {
                    "id": match.get("homeTeam", {}).get("id"),
                    "name": match.get("homeTeam", {}).get("name"),
                },
                "awayTeam": {
                    "id": match.get("awayTeam", {}).get("id"),
                    "name": match.get("awayTeam", {}).get("name"),
                },
                "score": {"home": home_score, "away": away_score},
                "status": status,
                "startTime": match.get("utcDate"),
                "location": {},
                "goals": [],
            }
        elif provider == "rapidapi":

            status_info = match.get("status", {})
            status = "FINISHED" if status_info.get("finished") else ("LIVE" if status_info.get("started") else "SCHEDULED")
            home = match.get("home", {})
            away = match.get("away", {})
            return {
                "id": str(match.get("id")),
                "sport": "Football",
                "league": str(match.get("tournamentId") or league),
                "leagueId": str(match.get("tournamentId") or league),
                "matchday": match.get("round"),
                "homeTeam": {"id": home.get("id"), "name": home.get("name")},
                "awayTeam": {"id": away.get("id"), "name": away.get("name")},
                "score": {"home": home.get("score") or 0, "away": away.get("score") or 0},
                "status": status,
                "startTime": status_info.get("utcTime"),
                "location": {},
                "goals": [],
            }
        else:
            return None
    except Exception as ex:
        logger.error(f"Error normalizing {provider} match: {ex}")
        return None


class FootballDataSource(DataSource):
    def __init__(self, api_url: str = "https://api.openligadb.de", api_key: Optional[str] = None):
        logger.info("Initializing FootballDataSource")
        self.api_url = api_url
        self.session: Optional[aiohttp.ClientSession] = None
        self._setup_retry_strategy()
        logger.info(f"FootballDataSource initialized with API URL: {api_url}")

        self.football_data_base_url: str = settings.FOOTBALL_DATA_API_BASE_URL
        self.football_data_token: Optional[str] = settings.FOOTBALL_DATA_API_TOKEN
        self.rapidapi_base_url: str = settings.RAPIDAPI_FOOTBALL_BASE_URL
        self.rapidapi_key: Optional[str] = settings.RAPIDAPI_FOOTBALL_KEY
        self.rapidapi_host: str = settings.RAPIDAPI_FOOTBALL_HOST

    def _setup_retry_strategy(self):
        self.retry_strategy = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=[500, 502, 503, 504]
        )
        self.adapter = HTTPAdapter(max_retries=self.retry_strategy, pool_connections=100, pool_maxsize=100)

    @contextmanager
    def _get_session(self):
        session = requests.Session()
        session.mount("http://", self.adapter)
        session.mount("https://", self.adapter)
        try:
            yield session
        finally:
            session.close()

    def get_active_leagues(self) -> List[Dict]:
        """Return active leagues for current season from OpenLigaDB."""
        try:
            with self._get_session() as session:
                response = session.get(f"{self.api_url}/getavailableleagues")
                if response.status_code != 200:
                    return []
                available_leagues = response.json()
                active_leagues = [
                    league for league in available_leagues
                    if str(league.get("leagueSeason")) == settings.CURRENT_SEASON
                ]
                if not active_leagues:

                    try:
                        seasons = [int(l.get("leagueSeason")) for l in available_leagues if l.get("leagueSeason")]
                        if seasons:
                            latest = str(max(seasons))
                            active_leagues = [l for l in available_leagues if str(l.get("leagueSeason")) == latest]
                    except Exception:
                        pass
                return active_leagues
        except Exception as ex:
            logger.error(f"get_active_leagues error: {ex}")
            return []

    def fetch_league_matches_for_task(self, league_code: str) -> List[Dict]:

        league_dict = {"leagueShortcut": league_code}
        return self._fetch_league_matches_sync(league=league_dict, current_season=settings.CURRENT_SEASON)

    def _fetch_league_from_football_data_org(self, league_code: str) -> List[Dict]:
        if not self.football_data_token:
            return []
        headers = {"X-Auth-Token": self.football_data_token}
        url = f"{self.football_data_base_url}/competitions/{league_code}/matches"
        try:
            with self._get_session() as session:
                resp = session.get(url, headers=headers)
                if resp.status_code != 200:
                    logger.warning(f"football-data.org {league_code} status {resp.status_code}")
                    return []
                payload = resp.json()
                return payload.get("matches", [])
        except Exception as ex:
            logger.error(f"football-data.org fetch error: {ex}")
            return []

    def _fetch_league_from_rapidapi(self, league_id: str) -> List[Dict]:
        if not self.rapidapi_key:
            return []
        headers = {
            "X-RapidAPI-Key": self.rapidapi_key,
            "X-RapidAPI-Host": self.rapidapi_host,
        }
        url = f"{self.rapidapi_base_url}/football-get-all-matches-by-league"
        params = {"leagueid": league_id}
        try:
            with self._get_session() as session:
                resp = session.get(url, headers=headers, params=params)
                if resp.status_code != 200:
                    logger.warning(f"RapidAPI league {league_id} status {resp.status_code}")
                    return []
                payload = resp.json()
                return payload.get("response", {}).get("matches", [])
        except Exception as ex:
            logger.error(f"RapidAPI fetch error: {ex}")
            return []

    def _normalize_from_football_data_org(self, match: Dict, league_code: str) -> Optional[Dict]:
        try:
            status = match.get("status", "SCHEDULED")
            full_time = match.get("score", {}).get("fullTime", {})
            home_score = full_time.get("homeTeam") or 0
            away_score = full_time.get("awayTeam") or 0
            return {
                "id": str(match.get("id")),
                "sport": "Football",
                "league": league_code,
                "leagueId": league_code,
                "matchday": match.get("matchday"),
                "homeTeam": {
                    "id": match.get("homeTeam", {}).get("id"),
                    "name": match.get("homeTeam", {}).get("name"),
                },
                "awayTeam": {
                    "id": match.get("awayTeam", {}).get("id"),
                    "name": match.get("awayTeam", {}).get("name"),
                },
                "score": {"home": home_score, "away": away_score},
                "status": status,
                "startTime": match.get("utcDate"),
                "location": {},
                "goals": [],
            }
        except Exception as ex:
            logger.error(f"normalize football-data.org error: {ex}")
            return None

    def _normalize_from_rapidapi(self, match: Dict, league_id: str) -> Optional[Dict]:
        try:
            status_info = match.get("status", {})
            status = "FINISHED" if status_info.get("finished") else ("LIVE" if status_info.get("started") else "SCHEDULED")
            home = match.get("home", {})
            away = match.get("away", {})
            return {
                "id": str(match.get("id")),
                "sport": "Football",
                "league": str(match.get("tournamentId") or league_id),
                "leagueId": str(match.get("tournamentId") or league_id),
                "matchday": match.get("round"),
                "homeTeam": {"id": home.get("id"), "name": home.get("name")},
                "awayTeam": {"id": away.get("id"), "name": away.get("name")},
                "score": {"home": home.get("score") or 0, "away": away.get("score") or 0},
                "status": status,
                "startTime": status_info.get("utcTime"),
                "location": {},
                "goals": [],
            }
        except Exception as ex:
            logger.error(f"normalize RapidAPI error: {ex}")
            return None

    async def _process_match(self, match: Dict) -> Optional[Dict]:
        try:
            match_dt_raw = match.get("matchDateTime")
            match_time = None
            if isinstance(match_dt_raw, str) and match_dt_raw:
                match_time = datetime.fromisoformat(match_dt_raw.replace('Z', '+00:00'))
            is_finished = bool(match.get("matchIsFinished", False))
            now = datetime.utcnow()

            if is_finished:
                status = "FINISHED"
            elif match_time and match_time <= now:
                status = "LIVE"
            else:
                status = "SCHEDULED"

            score_home = 0
            score_away = 0
            for result in (match.get("matchResults", []) or []):
                if not isinstance(result, Dict):
                    continue
                if result.get("resultTypeID") == 2:
                    score_home = result.get("pointsTeam1", 0) or 0
                    score_away = result.get("pointsTeam2", 0) or 0
                    break

            league_code = match.get("leagueShortcut")
            league_name = match.get("leagueName")
            return {
                "id": str(match.get("matchID")),
                "sport": "Football",
                "league": league_name or league_code,
                "leagueId": league_code or match.get("leagueId"),
                "matchday": match.get("group", {}).get("groupOrderID"),
                "homeTeam": {
                    "id": (match.get("team1") or {}).get("teamId"),
                    "name": (match.get("team1") or {}).get("teamName"),
                    "shortName": (match.get("team1") or {}).get("shortName"),
                    "iconUrl": (match.get("team1") or {}).get("teamIconUrl"),
                },
                "awayTeam": {
                    "id": (match.get("team2") or {}).get("teamId"),
                    "name": (match.get("team2") or {}).get("teamName"),
                    "shortName": (match.get("team2") or {}).get("shortName"),
                    "iconUrl": (match.get("team2") or {}).get("teamIconUrl"),
                },
                "score": {
                    "home": score_home,
                    "away": score_away
                },
                "status": status,
                "startTime": match.get("matchDateTime"),
                "location": {
                    "city": (match.get("location") or {}).get("locationCity"),
                    "stadium": (match.get("location") or {}).get("locationStadium"),
                },
                "goals": [
                    {
                        "scorer": goal.get("goalGetterName"),
                        "minute": goal.get("matchMinute"),
                        "score": f"{goal.get('scoreTeam1')}:{goal.get('scoreTeam2')}",
                        "isPenalty": goal.get("isPenalty", False),
                        "isOwnGoal": goal.get("isOwnGoal", False),
                    }
                    for goal in ((match.get("goals") or [])) if isinstance(goal, Dict)
                ]
            }
        except Exception as e:
            logger.error(f"Error processing match: {str(e)}")
            return None

    def _fetch_league_matches_sync(self, league: Dict, current_season: str) -> List[Dict]:
        process_id = os.getpid()
        logger.info(f"[Process {process_id}] Starting _fetch_league_matches_sync")
        matches = []
        league_id = league.get("leagueShortcut")
        if not league_id:
            logger.warning(f"[Process {process_id}] League has no shortcut: {league}")
            return matches

        try:
            with self._get_session() as session:
                logger.info(f"[Process {process_id}] Fetching current group for league {league_id}")
                response = session.get(f"{self.api_url}/getcurrentgroup/{league_id}")
                logger.info(f"[Process {process_id}] Got response status {response.status_code} for league {league_id}")

                if response.status_code == 200:
                    current_group = response.json()
                    group_id = current_group.get("groupOrderID")
                    logger.info(f"[Process {process_id}] Current group for league {league_id}: {group_id}")

                    if group_id:
                        url = f"{self.api_url}/getmatchdata/{league_id}/{current_season}/{group_id}"
                        logger.info(f"[Process {process_id}] Fetching matches from {url}")
                        match_response = session.get(url)
                        logger.info(f"[Process {process_id}] Got matches response status {match_response.status_code}")

                        if match_response.status_code == 200:
                            matches = match_response.json()

                            for m in matches:
                                try:
                                    m["leagueShortcut"] = league_id
                                except Exception:
                                    pass
                            logger.info(f"[Process {process_id}] Got {len(matches)} raw matches for league {league_id}")
                        else:
                            logger.error(f"[Process {process_id}] Failed to get matches for league {league_id}")
                else:
                    logger.error(f"[Process {process_id}] Failed to get current group for league {league_id}")

        except Exception as e:
            logger.error(f"[Process {process_id}] Error fetching matches for league {league_id}: {str(e)}",
                         exc_info=True)

        return matches

    def _process_match_sync(self, match: Dict) -> Optional[Dict]:
        process_id = os.getpid()
        try:
            match_dt_raw = match.get("matchDateTime")
            match_time = None
            if isinstance(match_dt_raw, str) and match_dt_raw:
                match_time = datetime.fromisoformat(match_dt_raw.replace('Z', '+00:00'))
            is_finished = bool(match.get("matchIsFinished", False))
            now = datetime.utcnow()

            if is_finished:
                status = "FINISHED"
            elif match_time and match_time <= now:
                status = "LIVE"
            else:
                status = "SCHEDULED"

            score_home = 0
            score_away = 0
            for result in (match.get("matchResults", []) or []):
                if not isinstance(result, Dict):
                    continue
                if result.get("resultTypeID") == 2:
                    score_home = result.get("pointsTeam1", 0) or 0
                    score_away = result.get("pointsTeam2", 0) or 0
                    break

            league_code = match.get("leagueShortcut")
            league_name = match.get("leagueName")
            processed_match = {
                "id": str(match.get("matchID")),
                "sport": "Football",
                "league": league_name or league_code,
                "leagueId": league_code or match.get("leagueId"),
                "matchday": match.get("group", {}).get("groupOrderID"),
                "homeTeam": {
                    "id": match.get("team1", {}).get("teamId"),
                    "name": match.get("team1", {}).get("teamName"),
                    "shortName": match.get("team1", {}).get("shortName"),
                    "iconUrl": match.get("team1", {}).get("teamIconUrl"),
                },
                "awayTeam": {
                    "id": match.get("team2", {}).get("teamId"),
                    "name": match.get("team2", {}).get("teamName"),
                    "shortName": match.get("team2", {}).get("shortName"),
                    "iconUrl": match.get("team2", {}).get("teamIconUrl"),
                },
                "score": {
                    "home": score_home,
                    "away": score_away
                },
                "status": status,
                "startTime": match.get("matchDateTime"),
                "location": {
                    "city": match.get("location", {}).get("locationCity"),
                    "stadium": match.get("location", {}).get("locationStadium"),
                },
                "goals": [
                    {
                        "scorer": goal.get("goalGetterName"),
                        "minute": goal.get("matchMinute"),
                        "score": f"{goal.get('scoreTeam1')}:{goal.get('scoreTeam2')}",
                        "isPenalty": goal.get("isPenalty", False),
                        "isOwnGoal": goal.get("isOwnGoal", False),
                    }
                    for goal in ((match.get("goals") or [])) if isinstance(goal, Dict)
                ]
            }
            logger.debug(f"[Process {process_id}] Successfully processed match {processed_match['id']}")
            return processed_match

        except Exception as e:
            logger.error(f"[Process {process_id}] Error processing match: {str(e)}")
            return None

    def fetch_data_parallel(self, num_processes: Optional[int] = None) -> List[Dict]:
        start_time = time.time()
        process_id = os.getpid()
        logger.info(f"[Process {process_id}] Starting parallel fetch_data")

        try:
            logger.info(f"[Process {process_id}] Fetching available leagues")
            with self._get_session() as session:
                response = session.get(f"{self.api_url}/getavailableleagues")
                logger.info(f"[Process {process_id}] Got leagues response status: {response.status_code}")

                if response.status_code != 200:
                    logger.error(f"[Process {process_id}] Failed to get available leagues")
                    return []

                available_leagues = response.json()
                active_leagues = [
                    league for league in available_leagues
                    if str(league.get("leagueSeason")) == settings.CURRENT_SEASON
                ]

                logger.info(f"[Process {process_id}] Found {len(active_leagues)} active leagues")

            if num_processes is None:
                num_processes = min(len(active_leagues), cpu_count())
            num_processes = max(1, min(num_processes, cpu_count() * 2))
            logger.info(f"[Process {process_id}] Using {num_processes} processes for match normalization")

            logger.info(f"[Process {process_id}] Starting parallel league data fetch")
            thread_workers = min(len(active_leagues), 8)
            with ThreadPoolExecutor(max_workers=thread_workers) as fetch_pool:
                fetch_func = partial(self._fetch_league_matches_sync,
                                     current_season=settings.CURRENT_SEASON)
                all_matches_raw = list(fetch_pool.map(fetch_func, active_leagues))
                logger.info(f"[Process {process_id}] Parallel fetch completed using {thread_workers} threads")

            matches_to_process = []
            for league_matches in all_matches_raw:
                if league_matches:
                    matches_to_process.extend(league_matches)

            logger.info(f"[Process {process_id}] Total matches to process: {len(matches_to_process)}")

            if matches_to_process:
                logger.info(f"[Process {process_id}] Starting parallel match normalization")
                process_pool_size = max(1, min(len(matches_to_process), cpu_count() * 2))
                with Pool(processes=process_pool_size) as process_pool:
                    processed_matches = process_pool.map(self._process_match_sync, matches_to_process)
                    logger.info(f"[Process {process_id}] Parallel normalization completed using {process_pool_size} processes")

                matches = [m for m in processed_matches if m is not None]
                logger.info(f"[Process {process_id}] Successfully processed {len(matches)} matches")
            else:
                matches = []
                logger.warning(f"[Process {process_id}] No matches to process")

            matches.sort(key=lambda x: (
                0 if x["status"] == "LIVE" else 1,
                datetime.fromisoformat(x["startTime"].replace("Z", "+00:00"))
            ))
            logger.info(f"[Process {process_id}] Matches sorted")

            end_time = time.time()
            execution_time = end_time - start_time
            logger.info(f"[Process {process_id}] Parallel execution completed in {execution_time:.2f} seconds")
            logger.info(f"[Process {process_id}] Total matches processed: {len(matches)}")


            augmented_matches: List[Dict] = list(matches)
            try:

                provider_tasks = []
                for mapping in settings.PROVIDER_LEAGUES:
                    provider = mapping.get("provider")
                    league = mapping.get("league")
                    if provider and league:
                        provider_tasks.append((provider, league))
                
                if provider_tasks:
                    logger.info(f"[Process {process_id}] Starting parallel external provider fetch for {len(provider_tasks)} leagues")
                    
                    def fetch_external_league(task):
                        provider, league = task
                        try:
                            if provider == "football-data.org":
                                raw_matches = self._fetch_league_from_football_data_org(league)
                                return [(m, league, provider) for m in raw_matches]
                            elif provider == "rapidapi":
                                raw_matches = self._fetch_league_from_rapidapi(league)
                                return [(m, league, provider) for m in raw_matches]
                            else:
                                logger.warning(f"Unknown provider: {provider}")
                                return []
                        except Exception as ex:
                            logger.error(f"Error fetching {provider} league {league}: {ex}")
                            return []
                    

                    with ThreadPoolExecutor(max_workers=min(8, len(provider_tasks))) as thread_pool:
                        external_results = thread_pool.map(fetch_external_league, provider_tasks)
                        logger.info(f"[Process {process_id}] External provider fetch completed")
                    

                    external_matches_to_normalize = []
                    for result_list in external_results:
                        external_matches_to_normalize.extend(result_list)
                    
                    if external_matches_to_normalize:
                        logger.info(f"[Process {process_id}] Starting parallel normalization of {len(external_matches_to_normalize)} external matches")
                        

                        normalize_pool_size = max(1, min(len(external_matches_to_normalize), cpu_count()))
                        with Pool(processes=normalize_pool_size) as normalize_pool:
                            normalized_external = normalize_pool.map(normalize_external_match_standalone, external_matches_to_normalize)
                            logger.info(f"[Process {process_id}] External match normalization completed")
                        

                        for normalized_match in normalized_external:
                            if normalized_match:
                                augmented_matches.append(normalized_match)
                        
                        logger.info(f"[Process {process_id}] Added {sum(1 for m in normalized_external if m)} external matches")
                    
            except Exception as ex:
                logger.error(f"[Process {process_id}] Augment providers error: {ex}")

            logger.info(f"[Process {process_id}] Final total matches: {len(augmented_matches)}")
            return augmented_matches

        except Exception as e:
            logger.error(f"[Process {process_id}] Error in parallel fetch_data: {str(e)}", exc_info=True)
            return []

    async def fetch_data(self, use_parallel: bool = True) -> Dict:
        try:
            start_time = time.time()
            logger.info("Starting fetch_data")
            if not self.session:
                logger.info("Creating new aiohttp session")
                timeout = aiohttp.ClientTimeout(total=30)
                self.session = aiohttp.ClientSession(timeout=timeout)

            all_matches = []
            current_season = settings.CURRENT_SEASON
            logger.info(f"Fetching data for season {current_season}")

            logger.info("Fetching available leagues")
            try:
                async with self.session.get(f"{self.api_url}/getavailableleagues") as response:
                    logger.info(f"Got leagues response with status {response.status}")
                    if response.status == 200:
                        available_leagues = await response.json()
                        active_leagues = [
                            league for league in available_leagues

                        ]
                        logger.info(f"Active leagues for season {current_season}: {len(active_leagues)}")
                    else:
                        logger.error(f"Failed to get available leagues. Status: {response.status}")
                        return []
            except Exception as e:
                logger.error(f"Error fetching available leagues: {str(e)}")
                return []

            tasks = []
            for league in active_leagues:
                if use_parallel:
                    task = asyncio.create_task(self._fetch_league_matches_async(league, current_season))
                    tasks.append(task)
                else:
                    matches = await self._fetch_league_matches_async(league, current_season)
                    all_matches.extend(matches)

            if use_parallel:
                league_matches_lists = await asyncio.gather(*tasks, return_exceptions=True)
                for matches in league_matches_lists:
                    if isinstance(matches, list):
                        all_matches.extend(matches)
                    else:
                        logger.error(f"Error in league fetch: {matches}")

            end_time = time.time()
            execution_time = end_time - start_time
            logger.info(f"Total execution time: {execution_time:.2f} seconds")
            logger.info(f"Total matches processed: {len(all_matches)}")

            all_matches.sort(key=lambda x: (
                0 if x["status"] == "LIVE" else 1,
                datetime.fromisoformat(x["startTime"].replace("Z", "+00:00"))
            ))

            return all_matches

        except Exception as e:
            logger.error(f"Error in fetch_data: {str(e)}")
            return []
        finally:
            if not use_parallel:
                await self.cleanup()

    async def _fetch_league_matches_async(self, league: Dict, current_season: str) -> List[Dict]:
        matches = []
        league_id = league.get("leagueShortcut")
        if not league_id:
            logger.warning(f"League has no shortcut: {league}")
            return matches

        try:
            async with self.session.get(f"{self.api_url}/getcurrentgroup/{league_id}") as response:
                if response.status == 200:
                    current_group = await response.json()
                    group_id = current_group.get("groupOrderID")

                    if group_id:
                        url = f"{self.api_url}/getmatchdata/{league_id}/{current_season}/{group_id}"
                        async with self.session.get(url) as match_response:
                            if match_response.status == 200:
                                league_matches = await match_response.json()
                                for match in league_matches:

                                    try:
                                        match["leagueShortcut"] = league_id
                                    except Exception:
                                        pass
                                    processed_match = await self._process_match(match)
                                    if processed_match:
                                        matches.append(processed_match)

        except Exception as e:
            logger.error(f"Error fetching matches for league {league_id}: {str(e)}")

        return matches

    async def cleanup(self):
        if self.session and not self.session.closed:
            await self.session.close()
        self.session = None

    async def get_team_history(self, team_id: str, weeks_past: int = 1) -> List[Dict]:
        if not self.session:
            self.session = aiohttp.ClientSession()

        try:
            url = f"{self.api_url}/getmatchesbyteamid/{team_id}/{weeks_past}/0"
            async with self.session.get(url) as response:
                if not response.ok:
                    return []

                matches = await response.json()
                processed_matches = []

                for match in matches:
                    processed_match = await self._process_match(match)
                    if processed_match:
                        processed_matches.append(processed_match)

                return processed_matches

        except Exception as e:
            logger.error(f"Error fetching team history: {str(e)}")
            return []

    async def get_league_history(self, league_id: str, weeks_past: int = 1) -> List[Dict]:
        if not self.session:
            self.session = aiohttp.ClientSession()

        try:
            current_season = settings.CURRENT_SEASON

            url = f"{self.api_url}/getmatchdata/{league_id}/{current_season}"
            async with self.session.get(url) as response:
                if not response.ok:
                    return []

                matches = await response.json()
                processed_matches = []
                cutoff_date = datetime.utcnow() - timedelta(weeks=weeks_past)

                for match in matches:
                    processed_match = await self._process_match(match)
                    if processed_match:
                        match_date = datetime.fromisoformat(processed_match["startTime"].replace('Z', '+00:00'))
                        if match_date >= cutoff_date:
                            processed_matches.append(processed_match)

                processed_matches.sort(
                    key=lambda x: datetime.fromisoformat(x["startTime"].replace('Z', '+00:00')),
                    reverse=True
                )

                return processed_matches

        except Exception as e:
            logger.error(f"Error fetching league history: {str(e)}")
            return []

    async def process_data(self, raw_data: Dict) -> Dict:
        logger.info(f"Processing raw data: {raw_data}")

        matches = []
        if isinstance(raw_data, dict):
            if "data" in raw_data:
                matches = raw_data.get("data", {}).get("matches", [])
            else:
                matches = raw_data.get("matches", [])
        elif isinstance(raw_data, list):
            matches = raw_data

        logger.info(f"Extracted matches: {len(matches)}")

        if not matches:
            logger.warning("No matches found in data")
            return {
                "data": {
                    "live_score": {
                        "sports": []
                    },
                    "past_matches": {
                        "sports": []
                    }
                }
            }

        live_matches = [m for m in matches if m.get("status") == "LIVE"]
        past_matches = [m for m in matches if m.get("status") == "FINISHED"]
        scheduled_matches = [m for m in matches if m.get("status") == "SCHEDULED"]

        live_matches.extend(scheduled_matches)

        logger.info(f"Found {len(live_matches)} live/scheduled matches and {len(past_matches)} past matches")

        sports_data = [{
            "id": "football",
            "name": "Football",
            "matches": live_matches
        }]

        past_sports_data = [{
            "id": "football",
            "name": "Football",
            "matches": past_matches
        }]

        result = {
            "data": {
                "live_score": {
                    "sports": sports_data
                },
                "past_matches": {
                    "sports": past_sports_data
                }
            }
        }

        logger.info(f"Final result structure: {list(result['data'].keys())}")
        logger.info(f"Live/scheduled matches count: {len(live_matches)}")
        logger.info(f"Past matches count: {len(past_matches)}")
        return result

    async def get_live_scores(self) -> Dict:
        logger.info("Fetching live scores")
        all_matches = []
        all_sports = []

        for sport_name, source in self.sources.items():
            try:
                logger.info(f"Fetching data from {sport_name} source")
                raw_data = await source.fetch_data()
                logger.info(f"Raw data received from {sport_name}: {raw_data}")

                processed_data = await source.process_data(raw_data)
                logger.info(f"Processed data from {sport_name}: {processed_data}")

                data = processed_data.get("data", {})
                live_score_data = data.get("live_score", {})
                past_matches_data = data.get("past_matches", {})

                live_sports = live_score_data.get("sports", [])
                past_sports = past_matches_data.get("sports", [])

                for sport in live_sports + past_sports:
                    if sport.get("matches"):
                        all_matches.extend(sport.get("matches", []))
                all_sports.extend(live_sports)
                all_sports.extend(past_sports)

            except Exception as e:
                logger.error(f"Error fetching data from {sport_name} source: {str(e)}")
                continue

        all_matches.sort(key=lambda x: (
            0 if x.get("status") == "LIVE" else 1,
            datetime.fromisoformat(x.get("startTime", "").replace("Z", "+00:00"))
        ))

        result = {
            "status": "success",
            "data": {
                "matches": all_matches,
                "sports": all_sports
            }
        }
        logger.info(f"Final result: Total matches: {len(all_matches)}, Total sports: {len(all_sports)}")
        return result