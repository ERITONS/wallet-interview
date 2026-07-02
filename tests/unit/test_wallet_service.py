"""
Unit tests for WalletService.

These tests must NOT use a real database or make real HTTP calls.
Use fakes/stubs for WalletRepository and PaymentGateway.
"""
import uuid
from decimal import Decimal

import pytest

from src.gateway.base import PaymentIntent
from src.wallet.models import TransactionStatus, TransactionType, Wallet, WalletStatus
from src.wallet.schemas import DepositRequest, WithdrawRequest
from src.wallet.service import InsufficientFundsError, WalletFrozenError, WalletService


# ---------------------------------------------------------------------------
# Fakes — implement these as part of your submission
# ---------------------------------------------------------------------------

class FakeWalletRepository:
    """In-memory replacement for WalletRepository."""

    def __init__(self, wallet: Wallet | None):
        self.wallet = wallet
        self.transactions = []

    async def get_by_user_id(self, user_id: uuid.UUID):
        return self.wallet if self.wallet and self.wallet.user_id == user_id else None

    async def get_by_user_id_for_update(self, user_id: uuid.UUID):
        return await self.get_by_user_id(user_id)

    async def create_transaction(self, **kwargs):
        tx = type("FakeTransaction", (), {})()
        tx.id = uuid.uuid4()
        for key, value in kwargs.items():
            setattr(tx, key, value)
        self.transactions.append(tx)
        return tx


class FakeGateway:
    """Stub PaymentGateway that returns predictable results without HTTP calls."""

    def __init__(self, fail_payout: bool = False):
        self.fail_payout = fail_payout

    async def create_deposit_intent(self, amount, currency, metadata):
        return PaymentIntent("dep_test", None, "PENDING")

    async def create_payout(self, amount, destination, metadata):
        if self.fail_payout:
            raise RuntimeError("gateway unavailable")
        return PaymentIntent("payout_test", None, "PENDING")

    def verify_webhook(self, payload, signature):
        return {}


class FakeSession:
    async def commit(self):
        return None

    async def refresh(self, obj):
        return None


def make_service(wallet: Wallet | None, gateway: FakeGateway | None = None):
    service = WalletService(FakeSession(), gateway or FakeGateway())
    service.repo = FakeWalletRepository(wallet)
    return service


def make_wallet(balance=Decimal("100.00"), status=WalletStatus.ACTIVE):
    return Wallet(id=uuid.uuid4(), user_id=uuid.uuid4(), balance=balance, currency="BRL", status=status)


# ---------------------------------------------------------------------------
# Deposit tests
# ---------------------------------------------------------------------------

class TestDeposit:
    async def test_creates_pending_transaction_with_gateway_reference(self):
        wallet = make_wallet()
        service = make_service(wallet)

        tx = await service.deposit(wallet.user_id, DepositRequest(amount=Decimal("10.00")))

        assert tx.status == TransactionStatus.PENDING
        assert tx.type == TransactionType.DEPOSIT
        assert tx.gateway_reference == "dep_test"
        assert wallet.balance == Decimal("100.00")

    async def test_raises_when_wallet_frozen(self):
        wallet = make_wallet(status=WalletStatus.FROZEN)
        service = make_service(wallet)

        with pytest.raises(WalletFrozenError):
            await service.deposit(wallet.user_id, DepositRequest(amount=Decimal("10.00")))

    async def test_raises_when_wallet_not_found(self):
        pytest.skip("not implemented")


# ---------------------------------------------------------------------------
# Withdrawal tests
# ---------------------------------------------------------------------------

class TestWithdraw:
    async def test_debits_balance_before_gateway_call(self):
        wallet = make_wallet()
        service = make_service(wallet)

        tx = await service.withdraw(
            wallet.user_id,
            WithdrawRequest(amount=Decimal("25.00"), destination={"pix_key": "a@b.com"}),
        )

        assert wallet.balance == Decimal("75.00")
        assert tx.balance_before == Decimal("100.00")
        assert tx.balance_after == Decimal("75.00")
        assert tx.gateway_reference == "payout_test"

    async def test_raises_on_insufficient_funds(self):
        wallet = make_wallet(balance=Decimal("5.00"))
        service = make_service(wallet)

        with pytest.raises(InsufficientFundsError):
            await service.withdraw(
                wallet.user_id,
                WithdrawRequest(amount=Decimal("25.00"), destination={"pix_key": "a@b.com"}),
            )

    async def test_releases_reservation_on_gateway_failure(self):
        wallet = make_wallet()
        service = make_service(wallet, FakeGateway(fail_payout=True))

        with pytest.raises(RuntimeError):
            await service.withdraw(
                wallet.user_id,
                WithdrawRequest(amount=Decimal("25.00"), destination={"pix_key": "a@b.com"}),
            )

        assert wallet.balance == Decimal("100.00")
        assert service.repo.transactions[0].status == TransactionStatus.FAILED


# ---------------------------------------------------------------------------
# Transfer tests
# ---------------------------------------------------------------------------

class TestTransfer:
    async def test_debit_and_credit_are_linked(self):
        # Assert counterpart_transaction_id is set on both sides
        pytest.skip("not implemented")

    async def test_total_supply_is_conserved(self):
        # Assert sender_balance_after + receiver_balance_after == sender_balance_before + receiver_balance_before
        pytest.skip("not implemented")

    async def test_raises_on_insufficient_funds(self):
        pytest.skip("not implemented")

    async def test_raises_when_recipient_not_found(self):
        pytest.skip("not implemented")
