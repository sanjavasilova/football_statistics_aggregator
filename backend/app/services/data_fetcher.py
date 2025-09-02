import asyncio
import logging
import sys
from typing import Dict, List, Optional
from ..core.config import settings
from .base import DataSource
from .data_sources.football import FootballDataSource
from datetime import datetime, timedelta
from enum import Enum
import time
from fastapi.concurrency import run_in_threadpool
from concurrent.futures import ThreadPoolExecutor
import os
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)

class ExecutionMode(str, Enum):
    ASYNC = "async"
    PARALLEL = "parallel"
    SERIAL = "serial"


class DataFetcher:
    def __init__(self):
        logger.info("Initializing DataFetcher")
        self.sources = {
            "football": FootballDataSource()
        }
        self.executor = ThreadPoolExecutor(max_workers=10)
        logger.info("DataFetcher initialized with sources: %s", list(self.sources.keys()))



    async def get_all_matches(self, mode: ExecutionMode = ExecutionMode.ASYNC,
                              num_processes: Optional[int] = None) -> List[Dict]:
        all_matches: List[Dict] = []
        for sport_name, source in self.sources.items():
            try:
                if mode == ExecutionMode.PARALLEL:
                    raw_data = await run_in_threadpool(
                        lambda: source.fetch_data_parallel(num_processes)
                    )
                else:
                    raw_data = await source.fetch_data(use_parallel=(mode == ExecutionMode.ASYNC))
                if isinstance(raw_data, list):
                    all_matches.extend(raw_data)
                elif isinstance(raw_data, dict):
                    all_matches.extend(raw_data.get("matches", []))

                if not all_matches and mode != ExecutionMode.PARALLEL:
                    raw_data = await run_in_threadpool(
                        lambda: source.fetch_data_parallel(num_processes)
                    )
                    if isinstance(raw_data, list):
                        all_matches.extend(raw_data)
                    elif isinstance(raw_data, dict):
                        all_matches.extend(raw_data.get("matches", []))
            except Exception as e:
                logger.error(f"Error fetching from {sport_name}: {e}")
        return all_matches

    @staticmethod
    def filter_matches(matches: List[Dict], status: Optional[str] = None, league: Optional[str] = None) -> List[Dict]:
        filtered = matches
        if status and status.upper() != "ALL":
            filtered = [m for m in filtered if m.get("status") == status.upper()]
        if league:
            league_lower = league.lower()
            def match_league(m: Dict) -> bool:
                vals = [
                    str(m.get("league", "")).lower(),
                    str(m.get("leagueId", "")).lower(),
                    str(m.get("leagueCode", "")).lower(),
                ]
                return league_lower in vals
            filtered = [m for m in filtered if match_league(m)]
        return filtered

    async def get_live_scores(self, mode: ExecutionMode = ExecutionMode.ASYNC,
                              num_processes: Optional[int] = None) -> Dict:
        logger.info(f"Fetching live scores using mode: {mode}")
        start_time = time.time()
        all_matches = []

        try:
            for sport_name, source in self.sources.items():
                try:
                    logger.info(f"Fetching data from {sport_name} source using {mode} mode")

                    # Use the appropriate execution mode
                    if mode == ExecutionMode.PARALLEL:
                        raw_data = await run_in_threadpool(
                            lambda: source.fetch_data_parallel(num_processes)
                        )
                    else:
                        raw_data = await source.fetch_data(use_parallel=(mode == ExecutionMode.ASYNC))

                    logger.info(f"Raw data received from {sport_name}")

                    matches = []
                    if isinstance(raw_data, dict):
                        matches = raw_data.get("matches", [])
                    elif isinstance(raw_data, list):
                        matches = raw_data

                    live_matches = []
                    for match in matches:
                        try:
                            status = match.get("status", "")
                            if status == "LIVE":
                                live_matches.append(match)
                        except Exception as e:
                            logger.error(f"Error processing match: {e}", exc_info=True)
                            continue

                    all_matches.extend(live_matches)

                except Exception as e:
                    logger.error(f"Error fetching data from {sport_name} source: {str(e)}", exc_info=True)
                    continue

            all_matches.sort(key=lambda x: datetime.fromisoformat(x["startTime"].replace('Z', '+00:00')))

            end_time = time.time()
            execution_time = end_time - start_time
            logger.info(f"Total execution time: {execution_time:.2f} seconds")
            logger.info(f"Total live matches found: {len(all_matches)}")

            result = {
                "status": "success",
                "data": {
                    "live_score": {
                        "sports": [{
                            "id": "football_live",
                            "name": "Football",
                            "matches": all_matches
                        }] if all_matches else []
                    }
                }
            }

            return result

        except Exception as e:
            logger.error(f"Error in get_live_scores: {str(e)}", exc_info=True)
            return {
                "status": "error",
                "data": {
                    "live_score": {
                        "sports": []
                    }
                },
                "error": str(e)
            }

    async def get_past_matches(self, days: int = 600, mode: ExecutionMode = ExecutionMode.ASYNC,
                               num_processes: Optional[int] = None) -> Dict:
        logger.info(f"Starting get_past_matches with mode={mode}, days={days}, processes={num_processes}")
        start_time = time.time()
        all_matches = []

        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            logger.info(f"Cutoff date for past matches: {cutoff_date}")

            for sport_name, source in self.sources.items():
                try:
                    logger.info(f"Processing source: {sport_name}")

                    if mode == ExecutionMode.PARALLEL:
                        logger.info(f"Using parallel execution for {sport_name}")
                        raw_data = await run_in_threadpool(
                            lambda: source.fetch_data_parallel(num_processes)
                        )
                        logger.info(f"Parallel execution completed for {sport_name}")
                    else:
                        logger.info(
                            f"Using {'async' if mode == ExecutionMode.ASYNC else 'serial'} execution for {sport_name}")
                        raw_data = await source.fetch_data(use_parallel=(mode == ExecutionMode.ASYNC))
                        logger.info(
                            f"{'Async' if mode == ExecutionMode.ASYNC else 'Serial'} execution completed for {sport_name}")

                    matches = []
                    if isinstance(raw_data, dict):
                        matches = raw_data.get("matches", [])
                    elif isinstance(raw_data, list):
                        matches = raw_data

                    logger.info(f"Got {len(matches)} matches from {sport_name}")

                    past_matches = []
                    for match in matches:
                        try:
                            match_date = datetime.fromisoformat(match.get("startTime", "").replace('Z', '+00:00'))
                            status = match.get("status", "")

                            if status == "FINISHED" and match_date >= cutoff_date:
                                past_matches.append(match)
                        except (ValueError, TypeError) as e:
                            logger.error(f"Error processing match date: {e}", exc_info=True)
                            continue

                    logger.info(f"Found {len(past_matches)} past matches within date range for {sport_name}")
                    all_matches.extend(past_matches)

                except Exception as e:
                    logger.error(f"Error processing source {sport_name}: {str(e)}", exc_info=True)
                    continue

            all_matches.sort(key=lambda x: datetime.fromisoformat(x["startTime"].replace('Z', '+00:00')), reverse=True)

            end_time = time.time()
            execution_time = end_time - start_time
            logger.info(f"Total execution time: {execution_time:.2f} seconds")
            logger.info(f"Total past matches found: {len(all_matches)}")

            result = {
                "status": "success",
                "data": {
                    "past_matches": {
                        "sports": [{
                            "id": "football_past",
                            "name": "Football",
                            "matches": all_matches
                        }] if all_matches else []
                    }
                }
            }

            return result

        except Exception as e:
            logger.error(f"Error in get_past_matches: {str(e)}", exc_info=True)
            return {
                "status": "error",
                "data": {
                    "past_matches": {
                        "sports": []
                    }
                },
                "error": str(e)
            }

    async def get_team_history(self, team_id: str, weeks_past: Optional[int] = 1) -> Dict:
        logger.info(f"Fetching team history for team {team_id}, weeks_past: {weeks_past}")
        all_matches = []

        try:
            for sport_name, source in self.sources.items():
                try:
                    matches = await source.get_team_history(team_id, weeks_past)
                    all_matches.extend(matches)
                except Exception as e:
                    logger.error(f"Error fetching team history from {sport_name} source: {str(e)}", exc_info=True)
                    continue

            return {
                "status": "success",
                "data": {
                    "matches": sorted(all_matches, key=lambda x: x["startTime"], reverse=True)
                }
            }
        except Exception as e:
            logger.error(f"Error in get_team_history: {str(e)}", exc_info=True)
            return {
                "status": "error",
                "data": {
                    "matches": []
                },
                "error": str(e)
            }

    async def get_league_history(self, league_id: str, weeks_past: Optional[int] = 1) -> Dict:
        logger.info(f"Fetching league history for league {league_id}, weeks_past: {weeks_past}")
        all_matches = []

        try:
            for sport_name, source in self.sources.items():
                try:
                    matches = await source.get_league_history(league_id, weeks_past)
                    all_matches.extend(matches)
                except Exception as e:
                    logger.error(f"Error fetching league history from {sport_name} source: {str(e)}", exc_info=True)
                    continue

            return {
                "status": "success",
                "data": {
                    "matches": sorted(all_matches, key=lambda x: x["startTime"], reverse=True)
                }
            }
        except Exception as e:
            logger.error(f"Error in get_league_history: {str(e)}", exc_info=True)
            return {
                "status": "error",
                "data": {
                    "matches": []
                },
                "error": str(e)
            }

    async def cleanup(self):
        logger.info("Cleaning up data sources")
        try:
            for source in self.sources.values():
                try:
                    await source.cleanup()
                except Exception as e:
                    logger.error(f"Error cleaning up source: {str(e)}", exc_info=True)
        finally:
            self.executor.shutdown(wait=True)

