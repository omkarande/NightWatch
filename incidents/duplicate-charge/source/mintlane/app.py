"""HTTP surface for the Mintlane payments API."""

import time

from fastapi import FastAPI
from pydantic import BaseModel, Field

from mintlane.charges import ChargeService

app = FastAPI(title="Mintlane")
_service = ChargeService()


class ChargeRequest(BaseModel):
    amount: int = Field(gt=0)
    idempotency_key: str = Field(min_length=1)


@app.post("/charges")
def create_charge(body: ChargeRequest) -> dict:
    return _service.create(body.amount, body.idempotency_key, now=time.time())


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
