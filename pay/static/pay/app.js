'use strict';
const $ = (id) => document.getElementById(id);
const amountEl = $('amount'), productEl = $('product'), msg = $('msg');

// Django CSRF: read the token the server set as a cookie and send it back as a
// header on our POST requests, so CSRF protection stays on (no csrf_exempt).
function getCookie(name) {
  const m = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
  return m ? decodeURIComponent(m.pop()) : '';
}
function postJSON(url, payload) {
  return fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCookie('csrftoken') },
    body: JSON.stringify(payload),
  });
}

function order() {
  return { amount: Number(amountEl.value), product: productEl.value.trim() || 'Demo order' };
}
function renderTotal() {
  const a = Number(amountEl.value);
  $('total').textContent = Number.isFinite(a) ? 'Rs. ' + a.toLocaleString('en-IN') : 'Rs. 0';
}
amountEl.addEventListener('input', renderTotal);
renderTotal();

function setBusy(on, note) {
  $('esewa').disabled = on; $('khalti').disabled = on;
  msg.className = 'msg'; msg.textContent = note || '';
}
function fail(text) { msg.className = 'msg err'; msg.textContent = text; $('esewa').disabled = false; $('khalti').disabled = false; }

function valid() {
  const a = Number(amountEl.value);
  if (!Number.isFinite(a) || a <= 0) { fail('Enter a valid amount.'); return false; }
  return true;
}

// eSewa: get signed fields from our server, then POST a real form to eSewa so the
// browser navigates to their hosted page.
$('esewa').addEventListener('click', async () => {
  if (!valid()) return;
  setBusy(true, 'Redirecting to eSewa\u2026');
  try {
    const r = await postJSON('/api/pay/esewa', order());
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || 'Could not start the payment.');
    const form = $('esewaForm');
    form.action = data.action; form.innerHTML = '';
    Object.entries(data.fields).forEach(([k, v]) => {
      const input = document.createElement('input');
      input.type = 'hidden'; input.name = k; input.value = v;
      form.appendChild(input);
    });
    form.submit();
  } catch (e) { fail(e.message); }
});

// Khalti: our server initiates and returns a payment_url; we send the user there.
$('khalti').addEventListener('click', async () => {
  if (!valid()) return;
  if (Number(amountEl.value) < 10) { fail('Khalti minimum is Rs. 10.'); return; }
  setBusy(true, 'Redirecting to Khalti\u2026');
  try {
    const r = await postJSON('/api/pay/khalti', order());
    const data = await r.json();
    if (!r.ok || !data.payment_url) throw new Error((data.error || 'Could not start the payment.') + (data.detail ? ' ' + JSON.stringify(data.detail) : ''));
    window.location.href = data.payment_url;
  } catch (e) { fail(e.message); }
});

// Show the live mode in the banner if a gateway is set to production.
fetch('/api/config').then((r) => r.json()).then((c) => {
  if (c.esewaEnv === 'production' || c.khaltiEnv === 'production') {
    const b = $('sandbox');
    b.textContent = 'LIVE MODE \u00b7 real payments \u00b7 eSewa: ' + c.esewaEnv + ' \u00b7 Khalti: ' + c.khaltiEnv;
    b.style.background = '#fde8e8'; b.style.borderColor = '#f3b4b4'; b.style.color = '#b02a2a';
  }
}).catch(() => {});
