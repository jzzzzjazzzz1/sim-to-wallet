"""Gateway helpers: eSewa signing + status, Khalti initiate + lookup.

All secret-key use lives here, on the server. Nothing in this module is ever
sent to the browser.
"""
import base64
import hashlib
import hmac

import requests
from django.conf import settings

TIMEOUT = 20  # seconds for outbound calls to the gateways


# ----- eSewa -----------------------------------------------------------------
def esewa_signature(message: str) -> str:
    """HMAC-SHA256 of `message` with the eSewa secret, Base64-encoded."""
    secret = settings.ESEWA["SECRET"].encode("utf-8")
    digest = hmac.new(secret, message.encode("utf-8"), hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


def esewa_status(total_amount, transaction_uuid) -> dict:
    """Ask eSewa's status API whether a transaction completed (server to server)."""
    try:
        resp = requests.get(
            settings.ESEWA["STATUS_URL"],
            params={
                "product_code": settings.ESEWA["PRODUCT_CODE"],
                "total_amount": total_amount,
                "transaction_uuid": transaction_uuid,
            },
            timeout=TIMEOUT,
        )
        return resp.json()
    except Exception as exc:  # network blocked / gateway down
        return {"status": "UNREACHABLE", "error": str(exc)}


# ----- Khalti ----------------------------------------------------------------
def _khalti_headers() -> dict:
    return {
        "Authorization": f"Key {settings.KHALTI['SECRET']}",
        "Content-Type": "application/json",
    }


def khalti_initiate(*, return_url, amount_paisa, order_id, product) -> tuple[bool, dict]:
    """Start a Khalti payment. Returns (ok, data) where data has pidx + payment_url."""
    try:
        resp = requests.post(
            f"{settings.KHALTI['BASE']}epayment/initiate/",
            headers=_khalti_headers(),
            json={
                "return_url": return_url,
                "website_url": settings.BASE_URL,
                "amount": amount_paisa,  # Khalti amounts are in paisa
                "purchase_order_id": order_id,
                "purchase_order_name": product,
            },
            timeout=TIMEOUT,
        )
        data = resp.json()
        return (resp.ok and bool(data.get("pidx")), data)
    except Exception as exc:
        return (False, {"error": "Could not reach Khalti.", "detail": str(exc)})


def khalti_lookup(pidx: str) -> dict:
    """Verify a Khalti payment by pidx. The lookup is the source of truth."""
    try:
        resp = requests.post(
            f"{settings.KHALTI['BASE']}epayment/lookup/",
            headers=_khalti_headers(),
            json={"pidx": pidx},
            timeout=TIMEOUT,
        )
        return resp.json()
    except Exception as exc:
        return {"status": "UNREACHABLE", "error": str(exc)}
