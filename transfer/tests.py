from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from .models import DemoSim, DemoWallet, Transfer


@override_settings(RATELIMIT_ENABLED=False)
class TransferTests(TestCase):
    def setUp(self):
        cache.clear()
        call_command("seed_demo", verbosity=0)

    def post(self, url, body, client=None):
        return (client or self.client).post(url, body, content_type="application/json")

    def start(self, provider="esewa", sim="9841234567", amount=500):
        return self.post("/api/transfer/start", {"provider": provider, "sim": sim, "amount": amount})

    def confirm(self, data, otp=None, pin="1111", client=None):
        url = f"/api/transfer/{data['transfer']['id']}/confirm"
        return self.post(url, {"otp": otp or data["demoOtp"], "pin": pin}, client)

    def balances(self, sim="9841234567", provider="esewa"):
        return (DemoSim.objects.get(number=sim).balance,
                DemoWallet.objects.get(provider=provider).balance)

    def test_successful_transfer_moves_money_once(self):
        data = self.start().json()
        self.assertEqual((data["transfer"]["fee"], data["transfer"]["net"]), ("15.00", "485.00"))
        self.assertEqual(self.confirm(data).status_code, 200)
        self.assertEqual(self.confirm(data).status_code, 409)  # replay
        self.assertEqual(self.balances(), (Decimal("920.50"), Decimal("3735.00")))

    def test_khalti_points(self):
        data = self.start("khalti", "9808451290").json()
        self.confirm(data)
        self.assertEqual(DemoWallet.objects.get(provider="khalti").points, 5)

    def test_esewa_points(self):
        self.confirm(self.start(amount=499).json())
        self.assertEqual(DemoWallet.objects.get(provider="esewa").points, 0)
        data = self.start(amount=500).json()
        self.assertEqual(data["transfer"]["points"], 5)
        self.confirm(data)
        self.assertEqual(DemoWallet.objects.get(provider="esewa").points, 5)

    def test_both_wallets_take_both_operators(self):
        for provider, sim, op in [("esewa", "9808451290", "Ncell"), ("khalti", "9841234567", "NTC")]:
            r = self.post("/api/transfer/start",
                          {"provider": provider, "sim": sim, "amount": 100, "operator": op})
            self.assertEqual(r.status_code, 200, (provider, op))
            self.assertEqual(self.confirm(r.json()).status_code, 200)

    def test_operator_must_match_number(self):
        r = self.post("/api/transfer/start",
                      {"provider": "esewa", "sim": "9841234567", "amount": 100, "operator": "Ncell"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("NTC number", r.json()["error"])
        r = self.post("/api/transfer/start",
                      {"provider": "esewa", "sim": "9841234567", "amount": 100, "operator": "Smart"})
        self.assertEqual(r.status_code, 400)

    def test_three_wrong_pins_cancel(self):
        data = self.start().json()
        for _ in range(3):
            self.assertEqual(self.confirm(data, pin="0000").status_code, 400)
        self.assertEqual(self.confirm(data).status_code, 409)
        self.assertEqual(self.balances()[0], Decimal("1420.50"))

    def test_expired_code(self):
        data = self.start().json()
        t = Transfer.objects.get()
        t.otp_sent_at -= timedelta(minutes=3)
        t.save()
        self.assertIn("expired", self.confirm(data).json()["error"])

    def test_bad_input(self):
        for amount in [49, 5001, "abc", "NaN", "Infinity", 100.5, None, 2000]:
            self.assertEqual(self.start(amount=amount).status_code, 400, amount)
        self.assertEqual(self.start(sim="1234567890").status_code, 400)
        self.assertEqual(self.start(provider="other").status_code, 400)

    def test_balance_cannot_be_spent_twice(self):
        a, b = self.start(amount=1000).json(), self.start(amount=1000).json()
        self.assertEqual(self.confirm(a).status_code, 200)
        self.assertEqual(self.confirm(b).status_code, 400)
        self.assertEqual(self.balances()[0], Decimal("420.50"))
        self.assertEqual(Transfer.objects.filter(status="completed").count(), 1)

    def test_daily_limit(self):
        DemoSim.objects.update(balance=20000)
        self.confirm(self.start(amount=4900).json())
        self.assertIn("Daily limit", self.start(amount=200).json()["error"])

    def test_other_visitor_cannot_confirm(self):
        data = self.start().json()
        self.assertEqual(self.confirm(data, client=Client()).status_code, 404)

    def test_csrf_enforced(self):
        client = Client(enforce_csrf_checks=True)
        r = self.post("/api/transfer/start", {}, client)
        self.assertEqual(r.status_code, 403)

    @override_settings(TRANSFER_DEMO=False)
    def test_disabled_outside_demo(self):
        self.assertEqual(self.start().status_code, 404)

    def test_three_transfers_per_day_per_sim(self):
        for _ in range(3):
            self.assertEqual(self.confirm(self.start(amount=100).json()).status_code, 200)
        r = self.start(amount=100)
        self.assertEqual(r.status_code, 429)
        self.assertIn("3 times a day", r.json()["error"])
        # A new browser session (cleared cookies) is still the same SIM.
        r = self.post("/api/transfer/start",
                      {"provider": "esewa", "sim": "9841234567", "amount": 100}, Client())
        self.assertEqual(r.status_code, 429)
        self.assertEqual(self.client.get("/api/transfer/sim/9841234567").json()["transfersLeftToday"], 0)

    def test_fourth_cannot_sneak_in_via_pending_transfers(self):
        pending = [self.start(amount=100).json() for _ in range(4)]
        for data in pending[:3]:
            self.assertEqual(self.confirm(data).status_code, 200)
        self.assertEqual(self.confirm(pending[3]).status_code, 429)
        self.assertEqual(Transfer.objects.filter(status="completed").count(), 3)
        self.assertEqual(self.balances()[0], Decimal("1120.50"))

    def test_wrong_pins_lock_sim_for_the_day(self):
        for _ in range(2):
            data = self.start().json()
            for _ in range(3):
                self.confirm(data, pin="0000")
        self.assertEqual(self.start().status_code, 429)

    def test_wrong_pin_limit_spans_pending_transfers(self):
        opened = [self.start().json() for _ in range(4)]
        for data in opened[:2]:
            for _ in range(3):
                self.confirm(data, pin="0000")
        # Already-open transfers cannot be used for more guesses, even with the right PIN.
        self.assertEqual(self.confirm(opened[2]).status_code, 429)
        self.assertEqual(self.balances()[0], Decimal("1420.50"))

    def test_many_sims_cannot_flood_one_wallet(self):
        sims = ["9841000001", "9841000002", "9841000003", "9841000004"]
        for n in sims:
            DemoSim.objects.create(number=n, balance=5000)
        for n in sims[:3]:
            self.assertEqual(self.confirm(self.start(sim=n, amount=100).json()).status_code, 200)
        r = self.start(sim=sims[3], amount=100)
        self.assertEqual(r.status_code, 429)
        self.assertIn("wallet", r.json()["error"])

    def test_wallet_daily_amount_across_sims(self):
        DemoSim.objects.create(number="9841000001", balance=5000)
        DemoSim.objects.create(number="9841000002", balance=5000)
        self.confirm(self.start(sim="9841000001", amount=4000).json())
        r = self.start(sim="9841000002", amount=2000)
        self.assertEqual(r.status_code, 429)
        self.assertIn("Wallet daily limit", r.json()["error"])

    def test_wallet_limit_rechecked_at_confirm(self):
        sims = ["9841000001", "9841000002", "9841000003", "9841000004"]
        for n in sims:
            DemoSim.objects.create(number=n, balance=5000)
        opened = [self.start(sim=n, amount=100).json() for n in sims]
        for data in opened[:3]:
            self.assertEqual(self.confirm(data).status_code, 200)
        self.assertEqual(self.confirm(opened[3]).status_code, 429)
        self.assertEqual(DemoSim.objects.get(number=sims[3]).balance, Decimal("5000"))

    def test_topup_bonus_is_never_profitable(self):
        from . import services
        from .checks import fee_beats_recharge_bonus
        self.assertEqual(fee_beats_recharge_bonus(None), [])
        for amount in [50, 500, 2000, 5000]:
            paid = Decimal(amount)  # cash for the recharge card
            balance = int(paid * (1 + services.MAX_RECHARGE_BONUS_RATE))
            for provider in ["esewa", "khalti"]:
                fee, net, points = services.quote(provider, Decimal(min(balance, 5000)))
                self.assertLess(net + points, paid, (amount, provider))
        old = services.FEE_RATE
        services.FEE_RATE = Decimal("0.02")  # = 1% bonus + 1% points: must be refused
        try:
            self.assertEqual(fee_beats_recharge_bonus(None)[0].id, "transfer.E001")
        finally:
            services.FEE_RATE = old
        old = services.ESEWA_POINTS_MIN_AMOUNT
        services.ESEWA_POINTS_MIN_AMOUNT = Decimal("50")  # +5 on Rs. 50 = 10% back
        try:
            self.assertEqual(fee_beats_recharge_bonus(None)[0].id, "transfer.E001")
        finally:
            services.ESEWA_POINTS_MIN_AMOUNT = old

    def test_non_json_rejected(self):
        r = self.client.post("/api/transfer/start", "provider=esewa", content_type="text/plain")
        self.assertEqual(r.status_code, 415)


class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        call_command("seed_demo", verbosity=0)

    def test_per_ip_throttle(self):
        codes = [self.client.get("/api/transfer/sim/9841234567").status_code for _ in range(21)]
        self.assertEqual(codes[:20], [200] * 20)
        self.assertEqual(codes[20], 429)

    def test_security_headers(self):
        r = self.client.get("/transfer/")
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
