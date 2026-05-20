from fastapi import APIRouter, Depends, HTTPException, Request
from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession
from starkbank.error import InvalidSignatureError

from app.adapters.database import get_session
from app.services import events

router = APIRouter()


@router.post("/webhook", status_code=200)
async def webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    body = (await request.body()).decode()
    signature = request.headers.get("Digital-Signature", "")

    try:
        await events.process(body, signature, session)
    except InvalidSignatureError:
        raise HTTPException(status_code=400, detail="invalid signature")
    except Exception:
        logger.exception("webhook processing failed")
        raise HTTPException(status_code=500, detail="internal error")

    return {"status": "ok"}
