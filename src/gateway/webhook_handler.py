from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_session
from src.gateway.local_gateway import LocalGateway
from src.wallet.models import TransactionStatus, TransactionType
from src.wallet.repository import WalletRepository

router = APIRouter()


@router.post("/webhooks/gateway", status_code=status.HTTP_200_OK)
async def receive_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    raw_body = await request.body()
    signature = request.headers.get("stripe-signature") or request.headers.get("x-webhook-signature", "")
    try:
        event = LocalGateway().verify_webhook(raw_body, signature)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    gateway_reference = event.get("gateway_reference") or event.get("data", {}).get("gateway_reference")
    if not gateway_reference:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing gateway_reference")

    repo = WalletRepository(session)
    tx = await repo.get_by_gateway_reference(gateway_reference)
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    if tx.status in {TransactionStatus.COMPLETED, TransactionStatus.FAILED, "COMPLETED", "FAILED"}:
        return {"ok": True, "idempotent": True}

    event_type = event.get("type", "")
    wallet = await repo.get_for_update(tx.wallet_id)
    if wallet is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found")

    if event_type.endswith("failed"):
        if tx.type == TransactionType.WITHDRAWAL:
            wallet.balance += tx.amount
            tx.balance_after = wallet.balance
        tx.status = TransactionStatus.FAILED
    elif tx.type == TransactionType.DEPOSIT:
        before = wallet.balance
        wallet.balance += tx.amount
        tx.balance_before = before
        tx.balance_after = wallet.balance
        tx.status = TransactionStatus.COMPLETED
    else:
        tx.status = TransactionStatus.COMPLETED

    tx.extra_data = {**(tx.extra_data or {}), "webhook": event}
    await session.commit()
    return {"ok": True}
