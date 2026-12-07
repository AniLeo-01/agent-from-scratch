from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# Also export .env entries (e.g. ANTHROPIC_API_KEY) to the process for the SDK;
# pydantic-settings only validates them into config, it does not set os.environ.
load_dotenv()


class AgentConfig(BaseSettings):
  model_config = SettingsConfigDict(env_file=".env", extra="ignore")

  MODEL: str
  MAX_TURNS: int = 30
  MAX_TOOL_OUTPUT: int = 10000
  STATE: str = ".harness"
  TRANSCRIPT: str = ".harness/transcript.jsonl"

config = AgentConfig()