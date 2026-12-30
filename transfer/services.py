"""Business rules. Views call these; nothing here knows about HTTP."""
import hashlib
import hmac
import re
import secrets
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from . import gateways
from .models import PROVIDERS, Transfer

MIN_AMOUNT = Decimal("50")
MAX_DAILY = Decimal("5000")  # per SIM, per Nepal calendar day
FEE_RATE = Decimal("0.03")
KHALTI_POINT_RATE = Decimal("0.01")
# eSewa gives a flat +5 points, but only from Rs. 500: 5 points on a Rs. 50
# transfer would be 10% back and make topping up and transferring profitable.
ESEWA_POINTS = 5
ESEWA_POINTS_MIN_AMOUNT = Decimal("500")
OTP_TTL = timedelta(minutes=2)
RESEND_WAIT = timedelta(seconds=45)
MAX_ATTEMPTS = 3
MAX_OTP_SENDS = 3
DEMO_PIN = "1111"
# Per SIM (the "person" whose balance moves), per Nepal calendar day.
MAX_TRANSFERS_PER_DAY = 3      # completed transfers
MAX_STARTS_PER_DAY = 10        # OTPs requested; stops SMS bombing a number
MAX_WRONG_PINS_PER_DAY = 6     # wrong code/PIN guesses across all transfers
# Per receiving wallet, per Nepal day, however many SIMs feed it. Without this,
# someone with 10 SIMs could move 10x the per-SIM limit into one wallet.
MAX_WALLET_TRANSFERS_PER_DAY = 3
MAX_WALLET_DAILY = Decimal("5000")

# Recharge-bonus arbitrage guard. Recharge cards give a bonus (e.g. Rs 20 on
# Rs 2,000 = 1%). If FEE_RATE were not above bonus + Khalti points, topping up
# and transferring would earn money. Set this to the HIGHEST bonus any operator
# currently offers; the app refuses to start if the fee is too low (see checks.py).
MAX_RECHARGE_BONUS_RATE = Decimal("0.01")

# Prepaid prefixes. Extend as the operators add ranges.
OPERATORS = {
    "NTC": ("984", "985", "986", "974", "975", "976"),
    "Ncell": ("980", "981", "982", "970"),
}


class TransferError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def operator_for(number):
    if not re.fullmatch(r"[0-9]{10}", number or ""):
        return None
    return next((name for name, p in OPERATORS.items() if number.startswith(p)), None)


def parse_amount(raw):
    try:
        amount = Decimal(str(raw))
    except InvalidOperation:
        raise TransferError("Enter a valid amount.")
    if not amount.is_finite() or amount != amount.to_integral_value():
        raise TransferError("Enter a whole rupee amount.")
    if amount < MIN_AMOUNT:
        raise TransferError(f"Minimum transfer is Rs. {MIN_AMOUNT}.")
    if amount > MAX_DAILY:
        raise TransferError(f"Maximum is Rs. {MAX_DAILY:,} per day.")
    return amount.quantize(Decimal("0.01"))


def quote(provider, amount):
    fee = (amount * FEE_RATE).quantize(Decimal("0.01"), ROUND_HALF_UP)
    if provider == "khalti":
        points = int(amount * KHALTI_POINT_RATE)
    else:
        points = ESEWA_POINTS if amount >= ESEWA_POINTS_MIN_AMOUNT else 0
    return fee, amount - fee, points


def _today_start():
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def _completed_today(sim_number):
    return Transfer.objects.filter(
        sim_number=sim_number, status=Transfer.COMPLETED, completed_at__gte=_today_start()
    )


def used_today(sim_number):
    return _completed_today(sim_number).aggregate(total=Sum("amount"))["total"] or Decimal("0")


def _wallet_completed_today(provider, wallet_id):
    return Transfer.objects.filter(
        provider=provider, wallet_id=wallet_id,
        status=Transfer.COMPLETED, completed_at__gte=_today_start(),
    )


def _check_wallet_limits(provider, wallet_id, amount, already_counted=None):
    """Raise if this transfer would push the wallet over its daily limits.
    `already_counted` is a transfer that is already marked completed (at confirm)."""
    done = _wallet_completed_today(provider, wallet_id)
    if already_counted is not None:
        done = done.exclude(id=already_counted.id)
    if done.count() >= MAX_WALLET_TRANSFERS_PER_DAY:
        raise TransferError(
            f"This wallet can receive at most {MAX_WALLET_TRANSFERS_PER_DAY} transfers a day.", 429
        )
    used = done.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    if amount > MAX_WALLET_DAILY - used:
        raise TransferError(
            f"Wallet daily limit: it can still receive Rs. {MAX_WALLET_DAILY - used:,.0f} today.", 429
        )


def transfers_left_today(sim_number):
    return max(0, MAX_TRANSFERS_PER_DAY - _completed_today(sim_number).count())


def _check_daily_counts(sim_number):
    if transfers_left_today(sim_number) <= 0:
        raise TransferError(
            f"You can transfer at most {MAX_TRANSFERS_PER_DAY} times a day. Try again tomorrow.", 429
        )
    today = Transfer.objects.filter(sim_number=sim_number, created__gte=_today_start())
    if today.count() >= MAX_STARTS_PER_DAY:
        raise TransferError("Too many transfer requests for this number today.", 429)
    _check_wrong_pins(sim_number)


def _check_wrong_pins(sim_number):
    today = Transfer.objects.filter(sim_number=sim_number, created__gte=_today_start())
    wrong = today.aggregate(n=Sum("attempts"))["n"] or 0
    if wrong >= MAX_WRONG_PINS_PER_DAY:
        raise TransferError("Too many wrong code/PIN attempts today. Try again tomorrow.", 429)


def _check_funds(sim_number, amount):
    balance = gateways.sim_balance(sim_number)
    if balance is None:
        raise TransferError("This number is not in the demo telecom records.", 404)
    if amount > balance:
        raise TransferError("Not enough SIM balance.")
    left = MAX_DAILY - used_today(sim_number)
    if amount > left:
        raise TransferError(f"Daily limit: you can still move Rs. {left:,.0f} today.")


def _hash_otp(transfer_id, otp):
    return hmac.new(
        settings.SECRET_KEY.encode(), f"{transfer_id}:{otp}".encode(), hashlib.sha256
    ).hexdigest()


def _new_otp(transfer):
    otp = f"{secrets.randbelow(1_000_000):06d}"
    transfer.otp_hash = _hash_otp(transfer.id, otp)
    transfer.otp_sent_at = timezone.now()
    return otp  # a real system sends this by SMS and never returns it


def start(session_key, provider, sim_number, raw_amount, operator=None):
    # Both wallets accept both operators (NTC and Ncell).
    if provider not in dict(PROVIDERS):
        raise TransferError("Unknown wallet.")
    detected = operator_for(sim_number)
    if not detected:
        raise TransferError("Enter a valid 10-digit NTC or Ncell number.")
    if operator is not None and operator not in OPERATORS:
        raise TransferError("Choose NTC or Ncell.")
    if operator and operator != detected:
        raise TransferError(f"This is a {detected} number. Choose {detected} or enter a {operator} number.")
    amount = parse_amount(raw_amount)
    wallet = gateways.wallet_id(provider)
    if not wallet:
        raise TransferError("Demo data missing. Run: python manage.py seed_demo", 404)
    _check_daily_counts(sim_number)
    _check_funds(sim_number, amount)
    _check_wallet_limits(provider, wallet, amount)
    fee, net, points = quote(provider, amount)
    transfer = Transfer(
        session_key=session_key, provider=provider, wallet_id=wallet, sim_number=sim_number,
        amount=amount, fee=fee, net=net, points=points,
    )
    otp = _new_otp(transfer)
    transfer.save()
    return transfer, otp


def _locked(session_key, transfer_id):
    transfer = (
        Transfer.objects.select_for_update()
        .filter(id=transfer_id, session_key=session_key)
        .first()
    )
    if not transfer:
        raise TransferError("Transfer not found.", 404)
    if transfer.status != Transfer.PENDING:
        raise TransferError("This transfer is already closed.", 409)
    return transfer


@transaction.atomic
def resend(session_key, transfer_id):
    transfer = _locked(session_key, transfer_id)
    if transfer.otp_sends >= MAX_OTP_SENDS:
        raise TransferError("No more codes for this transfer. Start again.", 429)
    if timezone.now() - transfer.otp_sent_at < RESEND_WAIT:
        raise TransferError("Please wait before asking for another code.", 429)
    otp = _new_otp(transfer)
    transfer.otp_sends += 1
    transfer.save()
    return transfer, otp


def confirm(session_key, transfer_id, otp, pin):
    # Errors are raised after the block so failed attempts are still committed.
    error = None
    with transaction.atomic():
        transfer = _locked(session_key, transfer_id)
        # Checked here too, or opening many transfers first would give more guesses.
        _check_wrong_pins(transfer.sim_number)
        if timezone.now() - transfer.otp_sent_at > OTP_TTL:
            error = "The code has expired. Tap resend."
        elif not (
            hmac.compare_digest(transfer.otp_hash, _hash_otp(transfer.id, otp))
            and hmac.compare_digest(str(pin).encode(), DEMO_PIN.encode())
        ):
            transfer.attempts += 1
            left = MAX_ATTEMPTS - transfer.attempts
            error = f"Wrong code or PIN. {left} attempt(s) left."
            if left <= 0:
                transfer.status = Transfer.FAILED
                transfer.failure_reason = "Too many wrong attempts"
                error = "Too many wrong attempts. Transfer cancelled."
            transfer.save()
        else:
            # Claim the transfer first: only one request can move it off "pending".
            claimed = Transfer.objects.filter(id=transfer.id, status=Transfer.PENDING).update(
                status=Transfer.COMPLETED, completed_at=timezone.now()
            )
            if not claimed:
                raise TransferError("This transfer is already closed.", 409)
            # Serialise confirms for the same SIM and wallet so the checks below
            # see each other. Always lock SIM first, then wallet (no deadlocks).
            gateways.lock_sim(transfer.sim_number)
            gateways.lock_wallet(transfer.provider, transfer.wallet_id)
            _check_wallet_limits(
                transfer.provider, transfer.wallet_id, transfer.amount, already_counted=transfer
            )
            # Re-check limits now; they may have changed since the quote.
            # Raising here rolls the whole block back, including the claim above.
            if _completed_today(transfer.sim_number).count() > MAX_TRANSFERS_PER_DAY:
                raise TransferError(
                    f"You can transfer at most {MAX_TRANSFERS_PER_DAY} times a day.", 429
                )
            limit_left = MAX_DAILY - used_today(transfer.sim_number) + transfer.amount
            if transfer.amount > limit_left:
                raise TransferError("Daily limit reached.")
            try:
                gateways.debit_sim(transfer.sim_number, transfer.amount)
            except gateways.InsufficientBalance:
                raise TransferError("Not enough SIM balance.")
            gateways.credit_wallet(transfer.provider, transfer.net, transfer.points)
            transfer.refresh_from_db()
    if error:
        raise TransferError(error)
    return transfer
