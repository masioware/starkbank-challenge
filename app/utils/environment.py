from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    stark_project_id: str
    stark_private_key_base64: str
    stark_environment: str = "sandbox"

    database_url: str
    redis_url: str

    log_dev: bool = True

    model_config = {"env_file": ".env"}


settings = Settings()


def get_settings() -> Settings:
    return settings
