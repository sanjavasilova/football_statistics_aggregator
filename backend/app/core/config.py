from typing import List, Union, Optional, Dict
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    PROJECT_NAME: str = "Sports Live Data API"
    VERSION: str = "1.0.0"
    DEBUG: bool = True

    API_V1_STR: str = "/api/v1"

    CORS_ORIGINS: Union[str, List[str]] = ["http://localhost:3000", "http://127.0.0.1:3000", "*"]

    OPENLIGA_DB_URL: str = "https://api.openligadb.de"
    CURRENT_SEASON: str = "2024"


    FOOTBALL_DATA_API_BASE_URL: str = "https://api.football-data.org/v2"
    FOOTBALL_DATA_API_TOKEN: Optional[str] = "01917ccdf05146269a3030672f1c6a01"


    RAPIDAPI_FOOTBALL_BASE_URL: str = "https://free-api-live-football-data.p.rapidapi.com"
    RAPIDAPI_FOOTBALL_KEY: Optional[str] = "0dfa8ed149mshab4790343fec256p169953jsn64325295567c"
    RAPIDAPI_FOOTBALL_HOST: str = "free-api-live-football-data.p.rapidapi.com"


    PROVIDER_LEAGUES: List[Dict[str, str]] = [
        {"provider": "football-data.org", "league": "PL"},
        {"provider": "football-data.org", "league": "BL1"},
        {"provider": "football-data.org", "league": "PD"},
        {"provider": "football-data.org", "league": "SA"},
        {"provider": "football-data.org", "league": "ELC"},
        {"provider": "football-data.org", "league": "DED"},
        {"provider": "football-data.org", "league": "FL1"},
        {"provider": "football-data.org", "league": "EL"},
        {"provider": "football-data.org", "league": "CL"}

    ]


    KAFKA_ENABLED: bool = True
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_SECURITY_PROTOCOL: str = "PLAINTEXT"
    KAFKA_CLIENT_ID: str = "football-stats-aggregator"
    

    KAFKA_TOPIC_LEAGUE_TASKS: str = "league-tasks"
    KAFKA_TOPIC_MATCH_TASKS: str = "individual-match-tasks" 
    KAFKA_TOPIC_PROCESSED_MATCHES: str = "processed-matches"
    KAFKA_TOPIC_RAW_MATCHES: str = "raw-matches"
    

    KAFKA_RUN_WORKER: bool = True
    KAFKA_MATCH_WORKERS: int = 5
    

    KAFKA_SASL_MECHANISM: Optional[str] = None
    KAFKA_SASL_USERNAME: Optional[str] = None
    KAFKA_SASL_PASSWORD: Optional[str] = None



    CACHE_TTL: int = 30

    class Config:
        case_sensitive = True
        env_file = ".env"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()