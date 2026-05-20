import base64

import starkbank

from app.utils.environment import settings


def init_starkbank() -> None:
    base64_key = base64.b64decode(settings.stark_private_key_base64).decode()

    starkbank.user = starkbank.Project(
        environment=settings.stark_environment,
        id=settings.stark_project_id,
        private_key=base64_key,
    )
