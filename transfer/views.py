"""JSON API. CSRF protection stays on for every POST."""
import json
from functools import wraps

from django.conf import settings
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from config.ratelimit import ratelimit

from . import gateways, services
from .models import DemoWallet, Transfer


def _money(value):
    return f"{value:.2f}"


def _serialize(t):
    return {
        "id": str(t.id), "reference": t.reference, "provider": t.provider,
        "sim": t.sim_number, "operator": services.operator_for(t.sim_number),
        "amount": _money(t.amount), "fee": _money(t.fee), "net": _money(t.net),
        "points": t.points, "status": t.status,
        "completedAt": t.completed_at.isoformat() if t.completed_at else None,
    }


def _session_key(request):
    if "sid" not in request.session:
        from django.utils.crypto import get_random_string

        request.session["sid"] = get_random_string(32)
    return request.session["sid"]


def api(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        # The simulator has no real login, so it must never run as a live service.
        if not settings.TRANSFER_DEMO:
            raise Http404
        body = {}
        if request.method == "POST":
            if request.content_type != "application/json":
                return JsonResponse({"error": "Send JSON."}, status=415)
            try:
                body = json.loads(request.body or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return JsonResponse({"error": "Invalid request body."}, status=400)
        try:
            return JsonResponse(view(request, body, *args, **kwargs))
        except services.TransferError as exc:
            return JsonResponse({"error": str(exc)}, status=exc.status)

    return wrapped


@ensure_csrf_cookie
@require_GET
def page(request, provider=None):
    if not settings.TRANSFER_DEMO:
        raise Http404
    return render(request, "transfer/app.html")


@require_GET
@api
def wallet(request, body, provider):
    w = DemoWallet.objects.filter(provider=provider).first()
    if not w:
        raise services.TransferError("Demo data missing. Run: python manage.py seed_demo", 404)
    history = Transfer.objects.filter(
        session_key=_session_key(request), provider=provider, status=Transfer.COMPLETED
    )[:5]
    return {
        "holder": w.holder, "walletId": w.wallet_id, "balance": _money(w.balance),
        "points": w.points, "history": [_serialize(t) for t in history],
        "walletTransfersLeftToday": max(0, services.MAX_WALLET_TRANSFERS_PER_DAY
                                        - services._wallet_completed_today(provider, w.wallet_id).count()),
        "min": int(services.MIN_AMOUNT), "max": int(services.MAX_DAILY),
        "feeRate": float(services.FEE_RATE),
        "pointRate": float(services.KHALTI_POINT_RATE) if provider == "khalti" else 0,
        "flatPoints": services.ESEWA_POINTS if provider == "esewa" else 0,
        "flatPointsMin": int(services.ESEWA_POINTS_MIN_AMOUNT),
        "operators": services.OPERATORS,
    }


@require_GET
@ratelimit("sim", 20)
@api
def sim(request, body, number):
    operator = services.operator_for(number)
    if not operator:
        raise services.TransferError("Only NTC and Ncell prepaid numbers are supported.")
    balance = gateways.sim_balance(number)
    if balance is None:
        raise services.TransferError("This number is not in the demo telecom records.", 404)
    return {
        "operator": operator, "balance": _money(balance),
        "remainingToday": _money(services.MAX_DAILY - services.used_today(number)),
        "transfersLeftToday": services.transfers_left_today(number),
    }


@require_POST
@ratelimit("start", 5)
@api
def start(request, body):
    t, otp = services.start(
        _session_key(request), body.get("provider"), str(body.get("sim", "")), body.get("amount"),
        body.get("operator"),
    )
    return {"transfer": _serialize(t), "demoOtp": otp,
            "resendIn": int(services.RESEND_WAIT.total_seconds())}


@require_POST
@ratelimit("resend", 5)
@api
def resend(request, body, transfer_id):
    t, otp = services.resend(_session_key(request), transfer_id)
    return {"demoOtp": otp, "resendIn": int(services.RESEND_WAIT.total_seconds())}


@require_POST
@ratelimit("confirm", 10)
@api
def confirm(request, body, transfer_id):
    t = services.confirm(
        _session_key(request), transfer_id, str(body.get("otp", "")), str(body.get("pin", ""))
    )
    return {"transfer": _serialize(t)}
