"""Subscription checkout. With Stripe keys it opens Stripe Checkout, and only a signed webhook changes the plan.
Without keys the app runs in test mode: a plan can be switched to try its features, and no payment is claimed."""
import hashlib
import hmac
import json
import time

import httpx

from ..config import get_settings
from ..errors import ApiError


def mode() -> str:
    key = get_settings().stripe_secret_key
    return "test" if not key else "stripe_test" if key.startswith("sk_test_") else "live"


def checkout(user, tier: str) -> str:
    s = get_settings()
    price = {"advanced": s.stripe_price_advanced, "premium": s.stripe_price_premium}[tier]
    if not price:
        raise ApiError(503, "price_missing", "This plan does not have a price set up yet.")
    form = {"mode": "subscription", "line_items[0][price]": price, "line_items[0][quantity]": "1",
            "client_reference_id": str(user.id), "customer_email": user.email, "metadata[tier]": tier,
            "subscription_data[metadata][tier]": tier, "subscription_data[metadata][user]": str(user.id),
            "success_url": f"{s.app_url}/app/plans?checkout=done", "cancel_url": f"{s.app_url}/app/plans?checkout=cancelled"}
    try:
        res = httpx.post("https://api.stripe.com/v1/checkout/sessions", data=form, auth=(s.stripe_secret_key, ""), timeout=20)
        res.raise_for_status()
        return res.json()["url"]
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise ApiError(502, "payment_error", "The payment page could not be opened. You have not been charged.") from exc


def cancel(external_id: str) -> None:
    s = get_settings()
    try:
        httpx.delete(f"https://api.stripe.com/v1/subscriptions/{external_id}", auth=(s.stripe_secret_key, ""), timeout=20).raise_for_status()
    except httpx.HTTPError as exc:
        raise ApiError(502, "payment_error", "The subscription could not be cancelled. Please try again.") from exc


def verified_event(payload: bytes, header: str) -> dict:
    """Check Stripe's signature: HMAC-SHA256 over '<timestamp>.<body>', no more than five minutes old."""
    secret = get_settings().stripe_webhook_secret
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    stamp = next((v for k, v in parts if k == "t"), "0")
    expected = hmac.new(secret.encode(), stamp.encode() + b"." + payload, hashlib.sha256).hexdigest()
    ok = any(hmac.compare_digest(expected, v) for k, v in parts if k == "v1")
    if not secret or not ok or not stamp.isdigit() or abs(time.time() - int(stamp)) > 300:
        raise ApiError(400, "bad_signature", "The webhook signature is not valid.")
    return json.loads(payload)
