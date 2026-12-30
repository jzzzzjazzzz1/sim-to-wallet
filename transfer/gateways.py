"""The only two places that touch money. Replace these to go live.

Real versions need a written agreement with the telecom (to debit talk-time) and
with the wallet (to credit it). Neither publishes such an API today.
Both functions run inside the caller's database transaction. A real remote call
cannot be rolled back that way: add idempotency keys, a "processing" state and
reconciliation before connecting real services.
"""
from django.db.models import F

from .models import DemoSim, DemoWallet


class InsufficientBalance(Exception):
    pass


def sim_balance(number):
    sim = DemoSim.objects.filter(number=number).first()
    return sim.balance if sim else None


def lock_sim(number):
    """Row-lock the account for the rest of the transaction (no-op on SQLite,
    which already serialises writers). A real system locks its own per-SIM row."""
    list(DemoSim.objects.select_for_update().filter(number=number).values_list("pk"))


def wallet_id(provider):
    """The receiving wallet account. A real system takes it from the logged-in user."""
    wallet = DemoWallet.objects.filter(provider=provider).first()
    return wallet.wallet_id if wallet else None


def lock_wallet(provider, wallet_id):
    list(DemoWallet.objects.select_for_update()
         .filter(provider=provider, wallet_id=wallet_id).values_list("pk"))


def debit_sim(number, amount):
    # One conditional UPDATE, so two requests cannot spend the same balance.
    updated = DemoSim.objects.filter(number=number, balance__gte=amount).update(
        balance=F("balance") - amount
    )
    if not updated:
        raise InsufficientBalance


def credit_wallet(provider, amount, points):
    DemoWallet.objects.filter(provider=provider).update(
        balance=F("balance") + amount, points=F("points") + points
    )
