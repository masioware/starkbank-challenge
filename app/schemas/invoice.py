from pydantic import BaseModel, Field


class Invoice(BaseModel):
    stark_id: str
    name: str
    tax_id: str
    amount: int = Field(gt=0, description="Valor em centavos")
    cycle: int = Field(ge=1, le=8)


class CreditedInvoice(BaseModel):
    event_id: str
    stark_id: str
    amount: int = Field(gt=0, description="Valor pago em centavos")
    fee: int = Field(ge=0, description="Taxa cobrada em centavos")
