from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PULLI_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://pulli:pulli@127.0.0.1:5432/pulli"
    controls_dir: Path = ROOT / "controls"
    kolam_dir: Path = ROOT / "packages/kolam"
    results_dir: Path = ROOT / "benchmark/results"
    default_region: str = "us-east-1"

    model_host: Literal["ollama", "openai"] = "ollama"
    model: str = "qwen2.5-coder:7b"
    ollama_url: str = "http://127.0.0.1:11434"
    openai_url: str = ""
    openai_key: SecretStr = SecretStr("")

    sandbox_image: str = "pulli/sandbox:local"
    sandbox_seconds: int = Field(default=120, ge=10, le=600)
    runner_socket: Path | None = None

    news: bool = True
    github_token: SecretStr = SecretStr("")
    webhook_url: SecretStr = SecretStr("")
    public_url: str = "http://localhost:3000"

    emulator_image: str = "pulli/emulator:local"
    watches: int = Field(default=1, ge=1, le=4)
    look_seconds: int = Field(default=15, ge=5, le=300)

    worker_runs: int = Field(default=2, ge=1, le=16)
    runs_per_minute: int = Field(default=10, ge=1)

    @property
    def psycopg_url(self) -> str:
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)
