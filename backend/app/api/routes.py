from fastapi import APIRouter, HTTPException, Query, BackgroundTasks, Request
from ..services.data_fetcher import DataFetcher, ExecutionMode
from ..core.config import settings
from datetime import datetime, timedelta, timezone
import logging
from typing import Optional
import sys
from starlette.responses import JSONResponse
from concurrent.futures import ThreadPoolExecutor



logger = logging.getLogger(__name__)

def safe_parse_datetime(date_str: str) -> datetime:
    if not date_str:
        return datetime.now(timezone.utc)
    try:
        if date_str.endswith("Z"):
            date_str = date_str.replace("Z", "+00:00")
        elif "+" not in date_str and date_str.count("T") == 1:
            date_str += "+00:00"
        dt = datetime.fromisoformat(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return datetime.now(timezone.utc)

router = APIRouter()
data_fetcher = DataFetcher()


@router.get("/matches/live")
async def get_live_matches(
        mode: ExecutionMode = ExecutionMode.ASYNC,
        processes: Optional[int] = None,
        background_tasks: BackgroundTasks = None,
        request: Request = None,
        league: Optional[str] = Query(None, description="Filter by league code or name"),
        status: Optional[str] = Query("ALL", description="Filter by status: LIVE, FINISHED, SCHEDULED, ALL")
):
    try:
        logger.info(f"Starting live matches request (mode={mode}, processes={processes})")

        if processes is not None:
            processes = max(1, min(processes, 16))
            logger.info(f"Using {processes} processes")


        if settings.KAFKA_ENABLED and request and hasattr(request.app.state, "kafka") and request.app.state.kafka is not None:
            try:
                logger.info("🔄 Using Kafka-based distributed processing...")
                kafka_pipeline = request.app.state.kafka
                
                if kafka_pipeline and kafka_pipeline.enabled:
                    logger.info("🔄 Checking Kafka for recent processed matches...")
                    all_matches = await kafka_pipeline.get_processed_matches_with_timeout(timeout_seconds=3)
                    
                    if len(all_matches) < 5:
                        logger.info(f"⚠️ Only {len(all_matches)} matches in Kafka, using direct processing")
                        all_matches = await data_fetcher.get_all_matches(mode=mode, num_processes=processes)
                        logger.info(f"✅ Direct processing returned {len(all_matches)} matches")
                    else:
                        logger.info(f"✅ Using {len(all_matches)} matches from Kafka cache")
                
                else:
                    logger.warning("⚠️ Kafka pipeline not enabled, falling back to direct processing")
                    all_matches = await data_fetcher.get_all_matches(mode=mode, num_processes=processes)
                    
            except Exception as ex:
                logger.error(f"❌ Kafka processing error: {ex}")
                import traceback
                logger.error(traceback.format_exc())
                logger.info("🔄 Falling back to direct processing...")
                all_matches = await data_fetcher.get_all_matches(mode=mode, num_processes=processes)
        else:
            logger.info(f"🔄 Using direct processing (Kafka disabled or unavailable)")
            all_matches = await data_fetcher.get_all_matches(mode=mode, num_processes=processes)
        filtered = DataFetcher.filter_matches(all_matches, status or "ALL", league)
        filtered.sort(key=lambda x: (
            0 if x.get("status") == "LIVE" else 1,
            safe_parse_datetime(x.get("startTime", ""))
        ))
        result = {
            "status": "success",
            "data": {
                "live_score": {
                    "sports": [{
                        "id": "football_live",
                        "name": "Football",
                        "matches": filtered
                    }] if filtered else []
                }
            }
        }
        logger.info("Got scores from data fetcher")

        if background_tasks:
            background_tasks.add_task(data_fetcher.cleanup)

        if result.get("status") == "error":
            logger.error(f"Error in data fetcher: {result.get('error')}")
            raise HTTPException(status_code=500, detail=result.get("error", "Unknown error"))

        if not result.get("data", {}).get("live_score", {}).get("sports"):
            logger.warning("No live matches found")
            return JSONResponse(content={
                "status": "success",
                "data": {
                    "live_score": {
                        "sports": []
                    }
                }
            })

        logger.info(f"Returning live matches data")
        return JSONResponse(content=result)

    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error in get_live_matches: {str(e)}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": str(e),
                "data": {
                    "live_score": {
                        "sports": []
                    }
                }
            }
        )


@router.get("/matches/past")
async def get_past_matches(
        days: int = Query(500, ge=1, le=800),
        mode: ExecutionMode = ExecutionMode.ASYNC,
        processes: Optional[int] = None,
        background_tasks: BackgroundTasks = None,
        league: Optional[str] = Query(None, description="Filter by league code or name"),
        status: Optional[str] = Query("FINISHED", description="Status: FINISHED or ALL")
):
    try:
        logger.info(f"API: Starting past matches request - days={days}, mode={mode}, processes={processes}")

        if processes is not None:
            processes = max(1, min(processes, 16))
            logger.info(f"Using {processes} processes")

        logger.info("Calling data_fetcher.get_past_matches")
        all_matches = await data_fetcher.get_all_matches(mode=mode, num_processes=processes)

        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
        def within_days(m):
            try:
                match_time = safe_parse_datetime(m.get("startTime", ""))
                return match_time >= cutoff_date
            except Exception:
                return False
        recent = [m for m in all_matches if within_days(m)]
        filtered = [m for m in recent if m.get("status") == "FINISHED"]
        if status and status.upper() == "ALL":
            filtered = recent
        filtered = DataFetcher.filter_matches(filtered, status, league)
        filtered.sort(key=lambda x: safe_parse_datetime(x.get("startTime", "")), reverse=True)
        result = {
            "status": "success",
            "data": {
                "past_matches": {
                    "sports": [{
                        "id": "football_past",
                        "name": "Football",
                        "matches": filtered
                    }] if filtered else []
                }
            }
        }
        logger.info("Data fetcher call completed")

        if background_tasks:
            background_tasks.add_task(data_fetcher.cleanup)

        if result.get("status") == "error":
            logger.error(f"Error in data fetcher: {result.get('error')}")
            raise HTTPException(status_code=500, detail=result.get("error", "Unknown error"))

        sports_data = result.get("data", {}).get("past_matches", {}).get("sports", [])
        total_matches = sum(len(sport.get("matches", [])) for sport in sports_data)
        logger.info(f"Result summary: {total_matches} total matches across {len(sports_data)} sports")

        if not sports_data:
            logger.warning("No past matches found in result")
            return JSONResponse(content={
                "status": "success",
                "data": {
                    "past_matches": {
                        "sports": []
                    }
                }
            })

        logger.info("Returning successful response with matches")
        return JSONResponse(content=result)

    except HTTPException as he:
        raise he
    except ValueError as ve:
        logger.error(f"Validation error: {str(ve)}", exc_info=True)
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "error": str(ve),
                "data": {
                    "past_matches": {
                        "sports": []
                    }
                }
            }
        )
    except Exception as e:
        logger.error("Error in get_past_matches endpoint", exc_info=True)
        logger.error(f"Exception details: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": str(e),
                "data": {
                    "past_matches": {
                        "sports": []
                    }
                }
            }
        )


@router.get("/matches/history/{team_id}")
async def get_team_match_history(
        team_id: str,
        weeks_past: int = Query(1, ge=1, le=52),
        background_tasks: BackgroundTasks = None
):
    try:
        logger.info(f"Starting team history request for team {team_id}, weeks_past={weeks_past}")
        result = await data_fetcher.get_team_history(team_id, weeks_past)

        if background_tasks:
            background_tasks.add_task(data_fetcher.cleanup)

        if result.get("status") == "error":
            logger.error(f"Error in data fetcher: {result.get('error')}")
            raise HTTPException(status_code=500, detail=result.get("error", "Unknown error"))

        return JSONResponse(content=result)

    except HTTPException as he:
        raise he
    except ValueError as ve:
        logger.error(f"Validation error: {str(ve)}", exc_info=True)
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "error": str(ve),
                "data": {
                    "matches": []
                }
            }
        )
    except Exception as e:
        logger.error(f"Error in get_team_match_history: {str(e)}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": str(e),
                "data": {
                    "matches": []
                }
            }
        )


@router.get("/debug/kafka")
async def debug_kafka(request: Request = None):
    debug_info = {
        "kafka_enabled_setting": settings.KAFKA_ENABLED,
        "has_kafka_in_app_state": hasattr(request.app.state, "kafka") if request else False,
        "kafka_pipeline_enabled": None,
        "worker_tasks_count": 0,
        "topics_exist": []
    }
    
    if request and hasattr(request.app.state, "kafka"):
        kafka = request.app.state.kafka
        debug_info["kafka_pipeline_enabled"] = kafka.enabled if kafka else False
        debug_info["kafka_pipeline_object"] = "exists" if kafka else "None"
        debug_info["worker_tasks_count"] = len(getattr(request.app.state, "worker_tasks", []))
        

        if kafka and kafka.enabled:
            debug_info["kafka_status"] = "ready"
            debug_info["producer_available"] = kafka._producer is not None
        else:
            debug_info["kafka_not_ready"] = "Kafka is None or not enabled"
    
    return debug_info

@router.post("/matches/refresh")
async def trigger_manual_refresh(request: Request = None):
    try:
        if settings.KAFKA_ENABLED and request and hasattr(request.app.state, "kafka"):
            kafka = request.app.state.kafka
            if kafka and kafka.enabled:

                published = await kafka.publish_league_tasks()
                return {
                    "status": "success",
                    "message": f"Manual refresh triggered - {published} league tasks published to Kafka workers",
                    "refresh_time": datetime.now().isoformat(),
                    "note": "Data will be available in Kafka cache after workers process it"
                }
        
        return {
            "status": "info", 
            "message": "Manual refresh not available - Kafka disabled",
            "refresh_time": datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to trigger manual refresh: {str(e)}",
            "refresh_time": datetime.now().isoformat()
        }

@router.get("/matches/live/quick")
async def get_live_matches_quick(
        request: Request = None,
        league: Optional[str] = Query(None, description="Filter by league code or name"),
        status: Optional[str] = Query("ALL", description="Filter by status: LIVE, FINISHED, SCHEDULED, ALL")
):
    try:
        logger.info("⚡ Quick live matches request - using async mode only")
        

        all_matches = await data_fetcher.get_all_matches(mode=ExecutionMode.ASYNC, num_processes=1)
        
        filtered = DataFetcher.filter_matches(all_matches, status or "ALL", league)
        filtered.sort(key=lambda x: (
            0 if x.get("status") == "LIVE" else 1,
            safe_parse_datetime(x.get("startTime", ""))
        ))
        
        return {
            "status": "success",
            "data": {
                "live_score": {
                    "sports": [{
                        "id": "football_live",
                        "name": "Football", 
                        "matches": filtered
                    }] if filtered else []
                }
            },
            "metadata": {
                "total_matches": len(filtered),
                "response_time": "instant",
                "source": "direct_async"
            }
        }
    except Exception as e:
        logger.error(f"Quick endpoint error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/matches/history/league/{league_id}")
async def get_league_match_history(
        league_id: str,
        weeks_past: int = Query(1, ge=1, le=52),
        background_tasks: BackgroundTasks = None
):
    try:
        logger.info(f"Starting league history request for league {league_id}, weeks_past={weeks_past}")
        result = await data_fetcher.get_league_history(league_id, weeks_past)

        if background_tasks:
            background_tasks.add_task(data_fetcher.cleanup)

        if result.get("status") == "error":
            logger.error(f"Error in data fetcher: {result.get('error')}")
            raise HTTPException(status_code=500, detail=result.get("error", "Unknown error"))

        return JSONResponse(content=result)

    except HTTPException as he:
        raise he
    except ValueError as ve:
        logger.error(f"Validation error: {str(ve)}", exc_info=True)
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "error": str(ve),
                "data": {
                    "matches": []
                }
            }
        )
    except Exception as e:
        logger.error(f"Error in get_league_match_history: {str(e)}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": str(e),
                "data": {
                    "matches": []
                }
            }
        )


@router.get("/matches/{match_id}")
async def get_match_details(match_id: str):
    try:
        logger.info(f"Starting match details request for match {match_id}")
        match = await data_fetcher.get_match_details(match_id)
        if not match:
            logger.warning(f"Match not found: {match_id}")
            raise HTTPException(status_code=404, detail="Match not found")
        logger.info(f"Returning match details: {match}")
        return {"status": "success", "data": match}
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error in get_match_details: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/leagues/stats")
async def get_league_statistics(
        league: str = Query(..., description="League code or name"),
        days: int = Query(365, ge=1, le=2000),
        mode: ExecutionMode = ExecutionMode.ASYNC,
        processes: Optional[int] = None
):
    try:
        logger.info(f"Starting league stats for league={league}, days={days}")
        all_matches = await data_fetcher.get_all_matches(mode=mode, num_processes=processes)
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        def within_days(m):
            try:
                return datetime.fromisoformat(m.get("startTime", "").replace('Z', '+00:00')) >= cutoff_date
            except Exception:
                return False
        filtered = [m for m in all_matches if within_days(m)]
        filtered = DataFetcher.filter_matches(filtered, status="ALL", league=league)

        total_matches = len(filtered)
        finished_matches = [m for m in filtered if m.get("status") == "FINISHED"]
        live_matches = [m for m in filtered if m.get("status") == "LIVE"]
        scheduled_matches = [m for m in filtered if m.get("status") == "SCHEDULED"]

        def goals(m):
            try:
                return int(m.get("score", {}).get("home") or 0) + int(m.get("score", {}).get("away") or 0)
            except Exception:
                return 0

        total_goals = sum(goals(m) for m in filtered)
        total_goals_finished = sum(goals(m) for m in finished_matches)

        home_wins = sum(1 for m in finished_matches if (m.get("score", {}).get("home") or 0) > (m.get("score", {}).get("away") or 0))
        away_wins = sum(1 for m in finished_matches if (m.get("score", {}).get("away") or 0) > (m.get("score", {}).get("home") or 0))
        draws = len(finished_matches) - home_wins - away_wins

        avg_goals_per_match_all = (total_goals / total_matches) if total_matches else 0.0
        avg_goals_per_match_finished = (total_goals_finished / len(finished_matches)) if finished_matches else 0.0


        yellow_cards = None
        red_cards = None

        resp = {
            "status": "success",
            "data": {
                "league": league,
                "windowDays": days,
                "totals": {
                    "totalMatches": total_matches,
                    "finishedMatches": len(finished_matches),
                    "liveMatches": len(live_matches),
                    "scheduledMatches": len(scheduled_matches),
                    "totalGoals": total_goals,
                },
                "outcomes": {
                    "homeWins": home_wins,
                    "awayWins": away_wins,
                    "draws": draws,
                },
                "averages": {
                    "avgGoalsPerMatchAll": round(avg_goals_per_match_all, 2),
                    "avgGoalsPerMatchFinished": round(avg_goals_per_match_finished, 2),
                },
                "discipline": {
                    "yellowCards": yellow_cards,
                    "redCards": red_cards,
                }
            }
        }
        return JSONResponse(content=resp)
    except Exception as e:
        logger.error(f"Error in get_league_statistics: {str(e)}", exc_info=True)
        return JSONResponse(status_code=500, content={
            "status": "error",
            "error": str(e)
        })


@router.get("/sports")
async def get_available_sports():
    try:
        logger.info("Starting available sports request")
        leagues = []
        try:
            from app.services.data_sources.football import FootballDataSource
            src = FootballDataSource()
            leagues = [
                {"id": l.get("leagueShortcut"), "name": l.get("leagueName")}
                for l in src.get_active_leagues()
            ]
        except Exception as ex:
            logger.error(f"Failed to list leagues: {ex}")
        return {
            "status": "success",
            "data": {
                "sports": [{
                    "id": "football",
                    "name": "Football",
                    "leagues": leagues
                }]
            }
        }
    except Exception as e:
        logger.error(f"Error in get_available_sports: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/leagues/stats/bulk")
async def get_league_statistics_bulk(
        leagues: Optional[str] = Query(None, description="Comma-separated league codes or names; omit for all"),
        days: int = Query(365, ge=1, le=2000),
        mode: ExecutionMode = ExecutionMode.ASYNC,
        processes: Optional[int] = None
):
    try:
        logger.info(f"Starting bulk league stats for leagues={leagues}, days={days}")
        all_matches = await data_fetcher.get_all_matches(mode=mode, num_processes=processes)

        cutoff_date = datetime.utcnow() - timedelta(days=days)
        def within_days(m):
            try:
                return datetime.fromisoformat(m.get("startTime", "").replace('Z', '+00:00')) >= cutoff_date
            except Exception:
                return False
        recent = [m for m in all_matches if within_days(m)]


        observed_leagues = set()
        for m in recent:
            for key in ("leagueId", "league"):
                val = m.get(key)
                if val:
                    observed_leagues.add(str(val))
        if leagues:
            targets = [s.strip() for s in leagues.split(",") if s.strip()]
        else:
            targets = sorted(observed_leagues)

        def compute_for(league_code: str):
            items = DataFetcher.filter_matches(recent, status="ALL", league=league_code)
            total_matches = len(items)
            finished = [m for m in items if m.get("status") == "FINISHED"]
            live = [m for m in items if m.get("status") == "LIVE"]
            scheduled = [m for m in items if m.get("status") == "SCHEDULED"]

            def goals(m):
                try:
                    return int(m.get("score", {}).get("home") or 0) + int(m.get("score", {}).get("away") or 0)
                except Exception:
                    return 0

            total_goals = sum(goals(m) for m in items)
            total_goals_finished = sum(goals(m) for m in finished)
            home_wins = sum(1 for m in finished if (m.get("score", {}).get("home") or 0) > (m.get("score", {}).get("away") or 0))
            away_wins = sum(1 for m in finished if (m.get("score", {}).get("away") or 0) > (m.get("score", {}).get("home") or 0))
            draws = len(finished) - home_wins - away_wins
            avg_all = (total_goals / total_matches) if total_matches else 0.0
            avg_finished = (total_goals_finished / len(finished)) if finished else 0.0

            return {
                "league": league_code,
                "windowDays": days,
                "totals": {
                    "totalMatches": total_matches,
                    "finishedMatches": len(finished),
                    "liveMatches": len(live),
                    "scheduledMatches": len(scheduled),
                    "totalGoals": total_goals,
                },
                "outcomes": {
                    "homeWins": home_wins,
                    "awayWins": away_wins,
                    "draws": draws,
                },
                "averages": {
                    "avgGoalsPerMatchAll": round(avg_all, 2),
                    "avgGoalsPerMatchFinished": round(avg_finished, 2),
                },
                "discipline": {
                    "yellowCards": None,
                    "redCards": None,
                }
            }

        results = []
        if targets:
            with ThreadPoolExecutor(max_workers=min(8, len(targets))) as pool:
                for stat in pool.map(compute_for, targets):
                    results.append(stat)

        return JSONResponse(content={
            "status": "success",
            "data": {
                "count": len(results),
                "items": results
            }
        })
    except Exception as e:
        logger.error(f"Error in get_league_statistics_bulk: {str(e)}", exc_info=True)
        return JSONResponse(status_code=500, content={
            "status": "error",
            "error": str(e)
        })