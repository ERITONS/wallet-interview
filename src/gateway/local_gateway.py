import hashlib
import hmac
import json
import uuid
from decimal import Decimal

from src.config import settings
from src.gateway.base import PaymentIntent


class LocalGateway:
    """Deterministic gateway adapter for local development and tests."""

    async def create_deposit_intent(self, amount: Decimal, currency: str, metadata: dict) -> PaymentIntent:
        reference = f"dep_{uuid.uuid4().hex}"
        return PaymentIntent(gateway_reference=reference, client_secret=None, status="PENDING")

    async def create_payout(self, amount: Decimal, destination: dict, metadata: dict) -> PaymentIntent:
        reference = f"payout_{uuid.uuid4().hex}"
        return PaymentIntent(gateway_reference=reference, client_secret=None, status="PENDING")

    def verify_webhook(self, payload: bytes, signature: str) -> dict:
        expected = hmac.new(
            settings.stripe_webhook_secret.encode(), payload, hashlib.sha256
        ).hexdigest()
        if not signature or not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid webhook signature")
        return json.loads(payload.decode())
