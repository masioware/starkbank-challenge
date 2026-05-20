from pydantic import BaseModel, Field


class Recipient(BaseModel):
    name: str
    tax_id: str
    amount: int = Field(gt=0, description="Valor em centavos")
