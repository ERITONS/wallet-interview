import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_session
from src.auth.models import User
from src.auth.service import get_current_user
from src.gateway.base import PaymentGateway
from src.gateway.local_gateway import LocalGateway
from src.wallet.schemas import (
    DepositRequest,
    TransactionListResponse,
    TransactionResponse,
    TransferRequest,
    WalletResponse,
    WithdrawRequest,
)
from src.wallet.models import TransactionStatus, TransactionType
from src.wallet.service import InsufficientFundsError, RecipientNotFoundError, WalletFrozenError, WalletNotFoundError, WalletService

router = APIRouter()


def get_gateway() -> PaymentGateway:
    return LocalGateway()


def get_wallet_service(
    session: AsyncSession = Depends(get_session),
    gateway: PaymentGateway = Depends(get_gateway),
) -> WalletService:
    return WalletService(session, gateway)


@router.get("/wallet", response_model=WalletResponse)
async def get_wallet(
    current_user: User = Depends(get_current_user),
    service: WalletService = Depends(get_wallet_service),
):
    try:
        return await service.get_wallet(current_user.id)
    except WalletNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/wallet/deposit", response_model=TransactionResponse, status_code=status.HTTP_202_ACCEPTED)
async def deposit(
    body: DepositRequest,
    current_user: User = Depends(get_current_user),
    service: WalletService = Depends(get_wallet_service),
):
    try:
        return await service.deposit(current_user.id, body)
    except WalletFrozenError as e:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail=str(e))
    except WalletNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/wallet/withdraw", response_model=TransactionResponse, status_code=status.HTTP_202_ACCEPTED)
async def withdraw(
    body: WithdrawRequest,
    current_user: User = Depends(get_current_user),
    service: WalletService = Depends(get_wallet_service),
):
    try:
        return await service.withdraw(current_user.id, body)
    except InsufficientFundsError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except WalletFrozenError as e:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail=str(e))
    except WalletNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/wallet/transfer", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
async def transfer(
    body: TransferRequest,
    current_user: User = Depends(get_current_user),
    service: WalletService = Depends(get_wallet_service),
):
    try:
        debit, _ = await service.transfer(current_user.id, body)
        return debit
    except InsufficientFundsError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except RecipientNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except WalletFrozenError as e:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail=str(e))


@router.get("/transactions", response_model=TransactionListResponse)
async def list_transactions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    type: TransactionType | None = None,
    status_filter: TransactionStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    service: WalletService = Depends(get_wallet_service),
):
    wallet = await service.get_wallet(current_user.id)
    items, total = await service.repo.list_transactions(
        wallet.id, page=page, page_size=page_size, type=type, status=status_filter
    )
    return TransactionListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/transactions/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: WalletService = Depends(get_wallet_service),
):
    wallet = await service.get_wallet(current_user.id)
    tx = await service.repo.get_transaction(transaction_id, wallet.id)
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    return tx
