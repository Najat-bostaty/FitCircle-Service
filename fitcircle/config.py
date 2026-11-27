from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    database_path: str = "fitcircle.db"
    venues_path: Path = Path(__file__).parent.parent / "venues.json"
    extract_prompt_path: Path = Path(__file__).parent.parent / "prompts" / "extract.txt"
    reply_prompt_path: Path = Path(__file__).parent.parent / "prompts" / "reply.txt"

