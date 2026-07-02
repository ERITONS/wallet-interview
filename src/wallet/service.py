import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.gateway.base import PaymentGateway
from src.wallet.models import Transaction, TransactionStatus, TransactionType, Wallet, WalletStatus
from src.wallet.repository import WalletRepository
from src.wallet.schemas import DepositRequest, TransferRequest, WithdrawRequest


class InsufficientFundsError(Exception):
    pass


class WalletNotFoundError(Exception):
    pass


class WalletFrozenError(Exception):
    pass


class RecipientNotFoundError(Exception):
    pass


class WalletService:
    def __init__(self, session: AsyncSession, gateway: PaymentGateway):
        self.repo = WalletRepository(session)
        self.session = session
        self.gateway = gateway

    async def get_wallet(self, user_id: uuid.UUID) -> Wallet:
        wallet = await self.repo.get_by_user_id(user_id)
        if not wallet:
            raise WalletNotFoundError(f"No wallet found for user {user_id}")
        return wallet

    async def deposit(self, user_id: uuid.UUID, request: DepositRequest) -> Transaction:
        wallet = await self.repo.get_by_user_id(user_id)
        if not wallet:
            raise WalletNotFoundError(f"No wallet found for user {user_id}")
        self._assert_active(wallet)

        intent = await self.gateway.create_deposit_intent(
            request.amount,
            request.currency,
            {"user_id": str(user_id), "wallet_id": str(wallet.id)},
        )
        tx = await self.repo.create_transaction(
            wallet_id=wallet.id,
            type=TransactionType.DEPOSIT,
            amount=request.amount,
            balance_before=wallet.balance,
            balance_after=wallet.balance,
            status=TransactionStatus.PENDING,
            description=request.description,
            gateway_reference=intent.gateway_reference,
            extra_data={"client_secret": intent.client_secret, "gateway_status": intent.status},
        )
        await self.session.commit()
        await self.session.refresh(tx)
        return tx

    async def withdraw(self, user_id: uuid.UUID, request: WithdrawRequest) -> Transaction:
        wallet = await self.repo.get_by_user_id_for_update(user_id)
        if not wallet:
            raise WalletNotFoundError(f"No wallet found for user {user_id}")
        self._assert_active(wallet)
        if wallet.balance < request.amount:
            raise InsufficientFundsError("Insufficient funds")

        before = wallet.balance
        wallet.balance -= request.amount
        tx = await self.repo.create_transaction(
            wallet_id=wallet.id,
            type=TransactionType.WITHDRAWAL,
            amount=request.amount,
            balance_before=before,
            balance_after=wallet.balance,
            status=TransactionStatus.PENDING,
            description=request.description,
            extra_data={"destination": request.destination},
        )
        try:
            intent = await self.gateway.create_payout(
                request.amount,
                request.destination,
                {"user_id": str(user_id), "wallet_id": str(wallet.id), "transaction_id": str(tx.id)},
            )
            tx.gateway_reference = intent.gateway_reference
            tx.extra_data = {**(tx.extra_data or {}), "gateway_status": intent.status}
            await self.session.commit()
        except Exception:
            wallet.balance = before
            tx.status = TransactionStatus.FAILED
            tx.balance_after = before
            await self.session.commit()
            raise
        await self.session.refresh(tx)
        return tx

    async def transfer(self, sender_user_id: uuid.UUID, request: TransferRequest) -> tuple[Transaction, Transaction]:
        result = await self.session.execute(select(User).where(User.email == request.recipient_email.lower()))
        recipient = result.scalar_one_or_none()
        if recipient is None:
            raise RecipientNotFoundError("Recipient not found")
        if recipient.id == sender_user_id:
            raise RecipientNotFoundError("Recipient must be another user")

        sender = await self.repo.get_by_user_id_for_update(sender_user_id)
        receiver = await self.repo.get_by_user_id_for_update(recipient.id)
        if sender is None or receiver is None:
            raise WalletNotFoundError("Wallet not found")
        self._assert_active(sender)
        self._assert_active(receiver)
        if sender.balance < request.amount:
            raise InsufficientFundsError("Insufficient funds")

        sender_before = sender.balance
        receiver_before = receiver.balance
        sender.balance -= request.amount
        receiver.balance += request.amount

        debit = await self.repo.create_transaction(
            wallet_id=sender.id,
            type=TransactionType.TRANSFER_DEBIT,
            amount=request.amount,
            balance_before=sender_before,
            balance_after=sender.balance,
            status=TransactionStatus.COMPLETED,
            description=request.description,
            extra_data={"recipient_email": recipient.email},
        )
        credit = await self.repo.create_transaction(
            wallet_id=receiver.id,
            type=TransactionType.TRANSFER_CREDIT,
            amount=request.amount,
            balance_before=receiver_before,
            balance_after=receiver.balance,
            status=TransactionStatus.COMPLETED,
            description=request.description,
            extra_data={"sender_user_id": str(sender_user_id)},
        )
        debit.counterpart_transaction_id = credit.id
        credit.counterpart_transaction_id = debit.id
        await self.session.commit()
        await self.session.refresh(debit)
        await self.session.refresh(credit)
        return debit, credit

    def _assert_active(self, wallet: Wallet) -> None:
        if wallet.status == WalletStatus.FROZEN:
            raise WalletFrozenError("Wallet is frozen")
        if wallet.status == WalletStatus.CLOSED:
            raise WalletFrozenError("Wallet is closed")
