from django.core.management.base import BaseCommand

from transfer.models import DemoSim, DemoWallet, Transfer


class Command(BaseCommand):
    help = "Create (or reset) the demo SIMs and wallets used in the screens."

    def handle(self, *args, **options):
        Transfer.objects.all().delete()
        for number, balance in [("9841234567", "1420.50"), ("9808451290", "960.00")]:
            DemoSim.objects.update_or_create(number=number, defaults={"balance": balance})
        for provider, wallet_id, holder, balance in [
            ("esewa", "9841234567", "Aayush Shrestha", "3250.00"),
            ("khalti", "9808451290", "Sita Gurung", "2140.00"),
        ]:
            DemoWallet.objects.update_or_create(
                provider=provider,
                defaults={"wallet_id": wallet_id, "holder": holder, "balance": balance, "points": 0},
            )
        self.stdout.write("Demo data ready.")
