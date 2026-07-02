import uuid
from datetime import datetime
from typing import Optional

from langchain_core.tools import BaseTool, tool
from sqlalchemy import asc, desc, func, select

from src.wallet.models import Transaction, TransactionStatus, TransactionType
from src.wallet.repository import WalletRepository


def _parse_date(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _tx_to_dict(tx: Transaction) -> dict:
    return {
        "id": str(tx.id),
        "type": tx.type,
        "amount": str(tx.amount),
        "status": tx.status,
        "description": tx.description,
        "counterpart_transaction_id": str(tx.counterpart_transaction_id) if tx.counterpart_transaction_id else None,
        "gateway_reference": tx.gateway_reference,
        "created_at": tx.created_at.isoformat() if tx.created_at else None,
    }


def build_tools(repo: WalletRepository, user_id: uuid.UUID) -> list[BaseTool]:
    """
    Returns a list of LangChain tools scoped to a specific user.
    All tool queries must operate exclusively on data belonging to user_id.
    """

    @tool
    async def get_wallet_summary() -> dict:
        """Returns the current wallet balance, status, and metadata."""
        wallet = await repo.get_by_user_id(user_id)
        if wallet is None:
            return {"error": "wallet_not_found"}
        return {
            "wallet_id": str(wallet.id),
            "balance": str(wallet.balance),
            "currency": wallet.currency,
            "status": wallet.status,
            "updated_at": wallet.updated_at.isoformat() if wallet.updated_at else None,
        }

    @tool
    async def list_transactions(
        type: Optional[str] = None,
        status: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 20,
    ) -> dict:
        """
        Returns a paginated list of transactions.
        type: DEPOSIT | WITHDRAWAL | TRANSFER_DEBIT | TRANSFER_CREDIT
        status: PENDING | COMPLETED | FAILED | REVERSED
        start_date / end_date: ISO 8601 date strings (e.g. '2026-01-01')
        """
        wallet = await repo.get_by_user_id(user_id)
        if wallet is None:
            return {"items": [], "total": 0}
        items, total = await repo.list_transactions(
            wallet.id,
            page=1,
            page_size=min(limit, 100),
            type=TransactionType(type) if type else None,
            status=TransactionStatus(status) if status else None,
            start_date=_parse_date(start_date),
            end_date=_parse_date(end_date),
        )
        return {"items": [_tx_to_dict(tx) for tx in items], "total": total}

    @tool
    async def aggregate_transactions(
        operation: str,
        type: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> dict:
        """
        Computes an aggregation over the user's transactions.
        operation: SUM | AVG | COUNT | MAX | MIN
        type: optional transaction type filter
        """
        wallet = await repo.get_by_user_id(user_id)
        if wallet is None:
            return {"operation": operation, "value": "0"}
        op = operation.upper()
        expressions = {
            "SUM": func.coalesce(func.sum(Transaction.amount), 0),
            "AVG": func.coalesce(func.avg(Transaction.amount), 0),
            "COUNT": func.count(Transaction.id),
            "MAX": func.max(Transaction.amount),
            "MIN": func.min(Transaction.amount),
        }
        if op not in expressions:
            return {"error": "unsupported_operation"}
        query = select(expressions[op]).where(Transaction.wallet_id == wallet.id)
        if type:
            query = query.where(Transaction.type == TransactionType(type))
        if start_date:
            query = query.where(Transaction.created_at >= _parse_date(start_date))
        if end_date:
            query = query.where(Transaction.created_at <= _parse_date(end_date))
        value = await repo.session.scalar(query)
        return {"operation": op, "value": str(value or 0)}

    @tool
    async def get_top_transactions(
        n: int = 5,
        order: str = "largest",
        type: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> dict:
        """
        Returns the N largest or smallest transactions.
        order: 'largest' | 'smallest'
        """
        wallet = await repo.get_by_user_id(user_id)
        if wallet is None:
            return {"items": []}
        query = select(Transaction).where(Transaction.wallet_id == wallet.id)
        if type:
            query = query.where(Transaction.type == TransactionType(type))
        if start_date:
            query = query.where(Transaction.created_at >= _parse_date(start_date))
        if end_date:
            query = query.where(Transaction.created_at <= _parse_date(end_date))
        ordering = asc(Transaction.amount) if order == "smallest" else desc(Transaction.amount)
        rows = await repo.session.execute(query.order_by(ordering).limit(min(n, 100)))
        return {"items": [_tx_to_dict(tx) for tx in rows.scalars().all()]}

    @tool
    async def get_transaction_detail(transaction_id: str) -> dict:
        """Returns full details of a single transaction by its UUID."""
        wallet = await repo.get_by_user_id(user_id)
        if wallet is None:
            return {"error": "wallet_not_found"}
        tx = await repo.get_transaction(uuid.UUID(transaction_id), wallet.id)
        if tx is None:
            return {"error": "transaction_not_found"}
        return _tx_to_dict(tx)

    return [
        get_wallet_summary,
        list_transactions,
        aggregate_transactions,
        get_top_transactions,
        get_transaction_detail,
    ]
