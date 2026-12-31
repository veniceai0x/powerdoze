import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_path: Path
    executor: str
    docker_image: str
    docker_network: str
    request_timeout: float
    max_response_bytes: int


def get_settings() -> Settings:
    return Settings(
        database_path=Path(os.getenv("POWERDOZE_DB", "data/powerdoze.db")),
        executor=os.getenv("POWERDOZE_EXECUTOR", "local").lower(),
        docker_image=os.getenv("POWERDOZE_DOCKER_IMAGE", "powerdoze-worker:latest"),
        docker_network=os.getenv("POWERDOZE_DOCKER_NETWORK", "powerdoze-isolated"),
        request_timeout=float(os.getenv("POWERDOZE_REQUEST_TIMEOUT", "10")),
        max_response_bytes=int(os.getenv("POWERDOZE_MAX_RESPONSE_BYTES", "65536")),
    )
