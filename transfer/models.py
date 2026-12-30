import uuid

from django.db import models

PROVIDERS = (("esewa", "eSewa"), ("khalti", "Khalti"))


class DemoSim(models.Model):
    """Stand-in for the telecom's subscriber record. A real integration deletes this."""

    number = models.CharField(max_length=10, unique=True)
    balance = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.number} (Rs. {self.balance})"


class DemoWallet(models.Model):
    """Stand-in for the wallet provider's account. A real integration deletes this."""

    provider = models.CharField(max_length=8, choices=PROVIDERS, unique=True)
    wallet_id = models.CharField(max_length=10)
    holder = models.CharField(max_length=60)
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    points = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.provider}: {self.holder}"


class Transfer(models.Model):
    PENDING, COMPLETED, FAILED = "pending", "completed", "failed"
    STATUSES = ((PENDING, "Pending"), (COMPLETED, "Completed"), (FAILED, "Failed"))

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session_key = models.CharField(max_length=32, db_index=True)
    provider = models.CharField(max_length=8, choices=PROVIDERS)
    wallet_id = models.CharField(max_length=20, db_index=True, default="")
    sim_number = models.CharField(max_length=10, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)  # taken from SIM
    fee = models.DecimalField(max_digits=10, decimal_places=2)
    net = models.DecimalField(max_digits=10, decimal_places=2)  # added to wallet
    points = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING)
    failure_reason = models.CharField(max_length=120, blank=True)
    otp_hash = models.CharField(max_length=64)
    otp_sent_at = models.DateTimeField()
    otp_sends = models.PositiveSmallIntegerField(default=1)
    attempts = models.PositiveSmallIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]

    @property
    def reference(self):
        return f"BT-{self.id.hex[:10].upper()}"
