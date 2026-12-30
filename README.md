# eSewa + Khalti sandbox checkout (Django)

A small, runnable Django checkout that lets someone pay you with **their own eSewa or Khalti account**, using the official **sandbox** gateways. The payer logs in and approves on eSewa/Khalti's own page, and the money settles into a merchant account. No real money moves in sandbox mode.

This is a normal payment integration (accepting a payment), the thing eSewa and Khalti publish gateways for. It intentionally does **not**, and cannot, reach into anyone else's wallet or reverse a transfer; moving money out of an account always needs that account holder's own login and approval, which is exactly the step that keeps it safe.

## How it works (both gateways, same safe pattern)

1. The browser asks **your server** to start a payment.
2. Your server, holding the secret key, signs/initiates the payment and sends the user to the gateway.
3. The user **logs in and approves** on eSewa/Khalti with their own credentials.
4. The gateway redirects back to your server, which **verifies the result server-side** (signature + status/lookup + amount) before trusting it. The browser is never trusted to report "paid".

## Run it

Requirements: **Python 3.10+**.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
# open http://localhost:8000
```

Pick an amount, click **Pay with eSewa** or **Pay with Khalti**, and complete the payment on the gateway's sandbox page with the test login below. You'll be redirected back to a verified result page.

Running on `localhost` is fine: the gateways redirect the **user's browser** back to your machine, they don't call it directly.

## Test login details (sandbox only)

**eSewa** — eSewa ID `9806800001`–`9806800005`, password `Nepal@123`, MPIN `1122`, token/OTP `123456`.
**Khalti** — Khalti ID `9800000000`–`9800000005`, MPIN `1111`, OTP `987654`.

eSewa's sandbox merchant code (`EPAYTEST`) and secret are built in. **Khalti requires your own sandbox secret key**: sign up at <https://dev-admin.khalti.com>, copy your test secret key, and set `KHALTI_SECRET` (in `.env` or your shell) or edit `config/settings.py`. The default Khalti key is a shared public test key that may stop working at any time.

## Project layout

```
manage.py
requirements.txt
config/
  settings.py        Gateway + Django config (override with env vars / .env)
  urls.py            URL routes
pay/
  gateways.py        eSewa signing + status, Khalti initiate + lookup (secret-key use lives here)
  views.py           start + verify for eSewa and Khalti
  models.py          Order (stores the amount we intended to charge)
  templates/pay/     checkout.html, result.html
  static/pay/        style.css, app.js
.env.example         Copy to .env to override config
```

## What gets verified

- **eSewa**: the response comes back Base64-encoded in `?data=`. The server re-computes the HMAC-SHA256 signature over the fields eSewa says it signed and compares it, then calls the status API (`/api/epay/transaction/status/`) and checks the status is `COMPLETE` and the amount matches the order.
- **Khalti**: the redirect query string is ignored as untrusted; the server calls the lookup API (`epayment/lookup/`) with the `pidx` and treats only `status: "Completed"` with a matching amount as paid.

Amounts: eSewa uses rupees; **Khalti uses paisa** (the server multiplies by 100), with a Rs. 10 minimum.

**CSRF**: the two `/api/pay/*` POST endpoints keep Django's CSRF protection on. The checkout page sets the `csrftoken` cookie and `app.js` sends it back in the `X-CSRFToken` header; nothing is exempted.

## Going live

1. Get a real merchant account from eSewa and/or Khalti and your live keys.
2. Set `ESEWA_ENV=production`, `KHALTI_ENV=production`, and put your live `ESEWA_PRODUCT_CODE` / `ESEWA_SECRET` / `KHALTI_SECRET` in environment variables (never in git).
3. Set `BASE_URL` to your real https domain (gateways require a reachable return URL), set `DJANGO_DEBUG=0`, a long random `DJANGO_SECRET_KEY`, and `DJANGO_ALLOWED_HOSTS` to your domain.
4. Run behind a real WSGI server (gunicorn/uwsgi) and serve static files with `python manage.py collectstatic`.
5. Record each verified payment; the `Order` row already persists in the database.

## Security notes

- Secret keys live on the server only (in `config/settings.py` / env vars). They are never sent to the browser.
- Always confirm a payment with the server-side verify step (signature + status/lookup + amount). Never mark an order paid from the redirect alone.
- Check the amount the gateway reports against the amount you stored when you started the payment.
- Keep `.env` and `db.sqlite3` out of version control (`.gitignore` already does this).

## Limits

This is a sandbox demo: no user accounts or receipts, minimal input validation, SQLite. Add authentication, real logging and a production database before using it for real payments. Gateway APIs change; if something stops working, check the official docs at <https://developer.esewa.com.np> and <https://docs.khalti.com>.

---

# Mobile balance to wallet (prototype)

Moves prepaid SIM balance into an eSewa or Khalti wallet. **SIMs, wallets and SMS
are simulated. No real money or talk-time moves**, and this is not affiliated
with eSewa, Khalti, NTC or Ncell.

## Run

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # also resets the demo balances
python manage.py runserver
# open http://localhost:8000/transfer/
python manage.py test transfer
```

| Demo | SIM | Balance | Wallet |
|---|---|---|---|
| eSewa | 9841234567 (NTC) | Rs. 1,420.50 | Ram Hero |
| Khalti | 9808451290 (Ncell) | Rs. 960.00 | Sita Heroine |

PIN is `1111`. The one-time code is shown on screen. Never enter a real MPIN.

## Rules

Both eSewa and Khalti take NTC and Ncell prepaid numbers (pick the operator from the
dropdown; the server checks it matches the number). Rs. 50 minimum; Rs. 5,000 per SIM per day; **3 transfers per SIM per day**; 3% fee;
1% Khalti Points; +5 eSewa Points on transfers of Rs. 500 or more; code valid 2 minutes; resend after 45 seconds (3 codes at most);
3 wrong tries cancel; 6 wrong tries in a day lock the SIM until midnight; at most 10
transfer requests per SIM per day. Per IP: 5 starts, 5 resends, 10 confirms and
20 SIM lookups per minute (HTTP 429 after that).

Per receiving wallet, whatever number of SIMs are used: 3 transfers and Rs. 5,000
a day. The 3% fee must stay above the highest recharge-card bonus plus Khalti
points (`MAX_RECHARGE_BONUS_RATE` in `transfer/services.py`), otherwise topping up
and transferring would earn money; the app refuses to start if it does not.

## API

POSTs take JSON and need the `X-CSRFToken` header. A transfer can only be
confirmed by the browser session that started it.

| Method | Path | Body |
|---|---|---|
| GET | `/api/transfer/wallet/<esewa\|khalti>` | |
| GET | `/api/transfer/sim/<number>` | |
| POST | `/api/transfer/start` | `provider`, `sim`, `amount`, `operator` (optional: `NTC` or `Ncell`) |
| POST | `/api/transfer/<id>/resend` | |
| POST | `/api/transfer/<id>/confirm` | `otp`, `pin` |

## Changing the UI

The built files are already in `transfer/static/transfer/`, so Node is only
needed to edit: `cd frontend && npm install && npm run build`.

## Phone app

The web page is responsive. To ship an Android/iOS app, you can wrap it with
Capacitor, or write React Native screens against the same API (React web code
does not convert to React Native automatically). Either way the app needs token
login in place of browser cookies.

## Before it could ever be real

1. Agreements and APIs from the telecom (debit talk-time) and the wallet (credit).
2. Confirmation that regulators (NRB, NTA) permit turning airtime into wallet money.
3. Real user login, and proof the user owns the SIM (the telecom sends the OTP).
4. The wallet PIN is entered only inside the wallet's own app, never on our page.
5. Replace `transfer/gateways.py`; add idempotency, a "processing" state,
   reconciliation and refunds, rate limiting, PostgreSQL and audit logs.

## License

MIT. See [LICENSE](LICENSE).
