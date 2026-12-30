import { useEffect, useState } from 'react';
import { api, rs } from './api.js';
import { Row, Screen } from './ui.jsx';

export default function ConfirmScreen({ provider, wallet, order, onDone, onBack }) {
  const esewa = provider === 'esewa';
  const t = order.transfer;
  const [demoOtp, setDemoOtp] = useState(order.demoOtp);
  const [otp, setOtp] = useState('');
  const [pin, setPin] = useState('');
  const [wait, setWait] = useState(order.resendIn);
  const [error, setError] = useState('');
  const [closed, setClosed] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (wait <= 0) return;
    const id = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(id);
  }, [wait]);

  const ready = otp.length === 6 && pin.length === 4 && !closed;
  const digits = (setter, max) => (e) => setter(e.target.value.replace(/\D/g, '').slice(0, max));

  async function submit() {
    if (!ready || busy) return;
    setBusy(true); setError('');
    try {
      onDone((await api(`${t.id}/confirm`, { otp, pin })).transfer);
    } catch (e) {
      setError(e.message); setOtp(''); setPin(''); setBusy(false);
      if (e.status === 409 || /cancelled/.test(e.message)) setClosed(true);
    }
  }

  async function resend() {
    setError('');
    try {
      const d = await api(`${t.id}/resend`, {});
      setDemoOtp(d.demoOtp); setWait(d.resendIn); setOtp('');
    } catch (e) { setError(e.message); }
  }

  const clock = `00:${String(wait).padStart(2, '0')}`;

  return (
    <Screen
      title={esewa ? 'Confirm Transfer' : 'Verify & Load'}
      badge={esewa ? 'eSewa' : 'Khalti'}
      onBack={onBack}
      onSubmit={submit}
      footer={closed
        ? <button type="button" className="cta" onClick={onBack}>Start again</button>
        : <button className="cta" disabled={!ready || busy}>{busy ? 'Verifying…' : esewa ? 'Confirm & Credit eSewa' : 'Verify & Load Khalti'}</button>}
    >
      <div className="grid">
        <section className="card">
          <div className="labelrow">
            <small>{esewa ? 'Net Credit to eSewa' : 'You are loading'}</small>
            <span className="pill">{esewa ? `${t.operator} Prepaid` : `+${t.points} KP Bonus`}</span>
          </div>
          <div className="big">{rs(t.net)}</div>
          <div className="details">
            <Row label={esewa ? 'Source SIM' : `From ${t.operator} SIM`} value={<span className="mono">{t.sim}</span>} />
            <Row label={esewa ? 'Destination eSewa ID' : 'To Khalti Wallet'}
              value={esewa ? <span className="mono">{wallet.walletId}</span> : wallet.holder} />
            <Row label={`${esewa ? 'SIM deduction' : 'SIM Debit'} (incl. 3% fee)`} value={rs(t.amount)} />
          </div>
        </section>

        <section className="card">
          <h2>{esewa ? 'Security Verification' : 'Authorize Load'}</h2>
          <div className="smsbox">Demo SMS sent to <b className="mono">{t.sim}</b>: your OTP is <b className="mono">{demoOtp}</b>. Demo PIN is <b className="mono">1111</b>.</div>
          <div className="labelrow">
            <label htmlFor="otp">Enter your OTP</label>
            <button type="button" className="link" disabled={wait > 0 || closed} onClick={resend}>
              {esewa ? 'Resend' : 'Resend code'}{wait > 0 && ` (${clock})`}
            </button>
          </div>
          <div className="input"><input id="otp" inputMode="numeric" autoComplete="one-time-code" value={otp} onChange={digits(setOtp, 6)} /></div>
          <label htmlFor="pin">Demo PIN (4 digits), never your real MPIN</label>
          <div className="input"><input id="pin" type="password" inputMode="numeric" autoComplete="off" value={pin} onChange={digits(setPin, 4)} /></div>
          <p className="hint bad" role="alert">{error}</p>
        </section>
      </div>
    </Screen>
  );
}
