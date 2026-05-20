import asyncio

import starkbank

_DESTINATION = {
    "name": "Stark Bank S.A. - Banco de Investimento",
    "tax_id": "20.018.183/0001-80",
    "bank_code": "20018183",
    "branch_code": "0001",
    "account_number": "6341320293482496",
    "account_type": "payment",
}


async def execute(amount: int) -> str:
    stark_transfer = starkbank.Transfer(amount=amount, **_DESTINATION)
    results = await asyncio.to_thread(starkbank.transfer.create, [stark_transfer])
    return results[0].id
