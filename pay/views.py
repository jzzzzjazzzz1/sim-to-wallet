"""Views for the checkout.

Safe flow (both gateways):
  1. The browser asks THIS server to start a payment.
  2. The server (holding the secret key) signs/initiates and sends the user to
     the gateway, where they log in and approve with their own credentials.
  3. The gateway redirects the user back here.
  4. The server VERIFIES the result server-side (signature + status/lookup +
     amount) before trusting it. The browser is never trusted to report "paid".
"""
import base64
import hmac
import json
import logging
import time
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from config.ratelimit import ratelimit

from . import gateways
from .models import Order


MAX_ORDER_NPR = Decimal("100000")


# ----- helpers ---------------------------------------------------------------
def _parse_order(request):
    """Pull amount + product from a JSON request body. Returns (amount, product, error)."""
    try:
        body = json.loads(request.body or b"{}")
        if not isinstance(body, dict):
            raise ValueError
    except (ValueError, TypeError):
        return None, None, "Invalid request body."
    try:
        amount = Decimal(str(body.get("amount")))
    except (InvalidOperation, ValueError, TypeError):
        return None, None, "Invalid amount."
    # Reject NaN/Infinity, more than 2 decimals, and absurd amounts.
    if not amount.is_finite() or amount <= 0 or amount > MAX_ORDER_NPR:
        return None, None, "Invalid amount."
    if amount != amount.quantize(Decimal("0.01")):
        return None, None, "Amount can have at most 2 decimal places."
    product = str(body.get("product") or "Demo order")[:80]
    return amount, product, None


def _amount_str(amount: Decimal) -> str:
    """Canonical string for a rupee amount: '100' or '100.5'."""
    if amount == amount.to_integral_value():
        return str(int(amount))
    return format(amount.normalize(), "f")


def _yn(ok: bool) -> str:
    return "yes" if ok else "NO"


def _result(request, ok, provider, lines):
    rows = []
    for line in lines:
        key, sep, value = str(line).partition(":")
        rows.append({"k": key.strip(), "v": value.strip()} if sep else {"k": "", "v": key.strip()})
    return render(
        request,
        "pay/result.html",
        {"ok": ok, "provider": provider, "rows": rows},
    )


# ----- pages -----------------------------------------------------------------
@ensure_csrf_cookie
@require_GET
def checkout(request):
    return render(request, "pay/checkout.html")


@require_GET
def api_config(request):
    # No secrets here — just which mode each gateway is in.
    return JsonResponse(
        {
            "esewaEnv": settings.ESEWA["ENV"],
            "khaltiEnv": settings.KHALTI["ENV"],
            "baseUrl": settings.BASE_URL,
        }
    )


# ----- eSewa -----------------------------------------------------------------
@require_POST
@ratelimit("pay", 10)
def esewa_initiate(request):
    amount, product, error = _parse_order(request)
    if error:
        return JsonResponse({"error": error}, status=400)

    transaction_uuid = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
    total_amount = _amount_str(amount)
    product_code = settings.ESEWA["PRODUCT_CODE"]
    signature = gateways.esewa_signature(
        f"total_amount={total_amount},transaction_uuid={transaction_uuid},product_code={product_code}"
    )

    Order.objects.create(
        gateway="esewa",
        reference=transaction_uuid,
        product=product,
        amount_npr=amount,
    )

    return JsonResponse(
        {
            "action": settings.ESEWA["FORM_URL"],
            "fields": {
                "amount": total_amount,
                "tax_amount": "0",
                "total_amount": total_amount,
                "transaction_uuid": transaction_uuid,
                "product_code": product_code,
                "product_service_charge": "0",
                "product_delivery_charge": "0",
                "success_url": f"{settings.BASE_URL}/esewa/success",
                "failure_url": f"{settings.BASE_URL}/esewa/failure",
                "signed_field_names": "total_amount,transaction_uuid,product_code",
                "signature": signature,
            },
        }
    )


@require_GET
def esewa_success(request):
    data_param = request.GET.get("data")
    if not data_param:
        return _result(request, False, "eSewa", ["No payment data in the callback."])
    try:
        decoded = json.loads(base64.b64decode(data_param).decode("utf-8"))
    except Exception:
        return _result(request, False, "eSewa", ["Could not read the callback."])
    if not isinstance(decoded, dict):
        return _result(request, False, "eSewa", ["Could not read the callback."])

    # 1) Re-create the signature over exactly the fields eSewa says it signed.
    signed_names = str(decoded.get("signed_field_names", "")).split(",")
    message = ",".join(f"{f}={decoded.get(f)}" for f in signed_names)
    signature_ok = hmac.compare_digest(
        gateways.esewa_signature(message), str(decoded.get("signature", ""))
    )

    # 2) Confirm with eSewa's status API, server to server.
    status_body = gateways.esewa_status(decoded.get("total_amount"), decoded.get("transaction_uuid"))

    # 3) Match the amount against what we stored when we started the payment.
    order = Order.objects.filter(reference=decoded.get("transaction_uuid")).first()
    amount_ok = bool(order) and _amounts_match(order.amount_npr, decoded.get("total_amount"))
    completed = status_body.get("status") == "COMPLETE"
    ok = bool(signature_ok and completed and amount_ok)

    if order and order.status != "paid":
        order.status = "paid" if ok else "failed"
        order.save(update_fields=["status"])

    return _result(
        request,
        ok,
        "eSewa",
        [
            f"Transaction: {decoded.get('transaction_uuid')}",
            f"Reference / code: {decoded.get('transaction_code') or status_body.get('ref_id') or '-'}",
            f"Amount: Rs. {decoded.get('total_amount')}",
            f"Signature verified: {_yn(signature_ok)}",
            f"Status API: {status_body.get('status')}",
            f"Amount matches order: {_yn(amount_ok)}",
        ],
    )


@require_GET
def esewa_failure(request):
    return _result(request, False, "eSewa", ["The payment was cancelled or failed at eSewa."])


def _amounts_match(stored_npr, reported_total) -> bool:
    try:
        return Decimal(str(stored_npr)) == Decimal(str(reported_total))
    except (InvalidOperation, ValueError, TypeError):
        return False


# ----- Khalti ----------------------------------------------------------------
@require_POST
@ratelimit("pay", 10)
def khalti_initiate(request):
    amount, product, error = _parse_order(request)
    if error:
        return JsonResponse({"error": error}, status=400)

    amount_paisa = int((amount * 100).to_integral_value())
    if amount_paisa < 1000:
        return JsonResponse({"error": "Khalti minimum is Rs. 10."}, status=400)

    order_id = f"ORD-{int(time.time() * 1000)}"
    ok, data = gateways.khalti_initiate(
        return_url=f"{settings.BASE_URL}/khalti/return",
        amount_paisa=amount_paisa,
        order_id=order_id,
        product=product,
    )
    if not ok:
        # 400 if Khalti rejected it, 502 if we couldn't reach Khalti at all.
        status = 502 if "detail" in data and "status" not in data else 400
        # Gateway internals stay in the server log, not in the browser.
        logging.getLogger("security").warning("khalti initiate failed: %s", data)
        return JsonResponse({"error": "Khalti rejected the request."}, status=status)

    Order.objects.create(
        gateway="khalti",
        reference=order_id,
        product=product,
        amount_npr=amount,
        amount_paisa=amount_paisa,
        pidx=data["pidx"],
    )
    return JsonResponse({"payment_url": data["payment_url"], "pidx": data["pidx"]})


@require_GET
def khalti_return(request):
    pidx = request.GET.get("pidx", "")
    if not pidx:
        return _result(request, False, "Khalti", ["No pidx in the callback."])

    # The redirect's query string is NOT trustworthy; the lookup API is the truth.
    data = gateways.khalti_lookup(pidx)
    order = Order.objects.filter(pidx=pidx).first()
    reported_paisa = data.get("total_amount")
    amount_ok = bool(order) and str(order.amount_paisa) == str(reported_paisa)
    ok = bool(data.get("status") == "Completed" and amount_ok)

    if order and order.status != "paid":
        order.status = "paid" if ok else str(data.get("status", "failed")).lower()[:24]
        order.save(update_fields=["status"])

    rupees = (Decimal(str(reported_paisa or 0)) / 100).quantize(Decimal("0.01"))
    return _result(
        request,
        ok,
        "Khalti",
        [
            f"Order: {order.reference if order else '-'}",
            f"pidx: {pidx}",
            f"Transaction id: {data.get('transaction_id') or '-'}",
            f"Amount: Rs. {rupees}",
            f"Lookup status: {data.get('status')}",
            f"Amount matches order: {_yn(amount_ok)}",
        ],
    )
