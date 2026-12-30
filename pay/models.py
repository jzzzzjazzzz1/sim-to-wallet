from django.db import models


class Order(models.Model):
    """A pending/settled payment we started.

    We store the amount we intended to charge *before* sending the user to the
    gateway, so that when they come back we can check the gateway's reported
    amount against it and never trust the redirect alone.
    """

    GATEWAYS = (("esewa", "eSewa"), ("khalti", "Khalti"))

    gateway = models.CharField(max_length=16, choices=GATEWAYS)
    # eSewa: transaction_uuid. Khalti: our purchase_order_id.
    reference = models.CharField(max_length=80, unique=True)
    product = models.CharField(max_length=80, default="Demo order")
    amount_npr = models.DecimalField(max_digits=12, decimal_places=2)
    # Khalti works in paisa; kept here so the return check is exact.
    amount_paisa = models.PositiveIntegerField(default=0)
    pidx = models.CharField(max_length=80, blank=True, db_index=True)
    status = models.CharField(max_length=24, default="pending")
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.gateway}:{self.reference} ({self.status})"
