import { useEffect, useState } from 'react';
import { api, rs } from './api.js';
import { Icon, Row, Screen } from './ui.jsx';

const CHIPS = [100, 250, 500, 1000];

export default function AmountScreen({ provider, wallet, form, setForm, onNext, onBack }) {
  const esewa = provider === 'esewa';
  const [sim, setSim] = useState(null);
  const [simError, setSimError] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setSim(null); setSimError('');
    if (form.sim.length !== 10) return;
    let stale = false;
    api('sim/' + form.sim)
      .then((d) => !stale && setSim(d))
      .catch((e) => !stale && setSimError(e.message));
    return () => { stale = true; };
  }, [form.sim]);

  const amount = Number(form.amount) || 0;
  const fee = Math.round(amount * wallet.feeRate * 100) / 100;
  const net = amount - fee;
  const points = wallet.flatPoints
    ? (amount >= wallet.flatPointsMin ? wallet.flatPoints : 0)
    : Math.floor(amount * wallet.pointRate);

  let problem = '';
  if (form.amount && amount < wallet.min) problem = `Minimum transfer is Rs. ${wallet.min}.`;
  else if (amount > wallet.max) problem = `Maximum is Rs. ${wallet.max.toLocaleString('en-US')} per day.`;
  else if (sim && amount > Number(sim.balance)) problem = 'Not enough SIM balance.';
  else if (sim && amount > Number(sim.remainingToday)) problem = `You can still move ${rs(sim.remainingToday)} today.`;
  const wrongOperator = sim && form.operator && sim.operator !== form.operator;
  const simHint = simError
    || (wrongOperator && `This is a ${sim.operator} number. Choose ${sim.operator} above or enter a ${form.operator} number.`)
    || 'Choose NTC or Ncell, then enter the prepaid number';
  const ready = sim && !wrongOperator && amount >= wallet.min && !problem;

  async function submit() {
    if (!ready || busy) return;
    setBusy(true); setError('');
    try {
      onNext(await api('start', { provider, sim: form.sim, amount, operator: form.operator }));
    } catch (e) { setError(e.message); setBusy(false); }
  }

  const set = (key, max) => (e) => {
    setError('');
    setForm({ ...form, [key]: e.target.value.replace(/\D/g, '').slice(0, max) });
  };
  const netText = ready ? rs(net) + ' ' : '';

  return (
    <Screen
      title={esewa ? 'Mobile Balance to eSewa' : 'Load from SIM'}
      subtitle={esewa ? 'Instant SIM Credit Load' : 'Khalti wallet'}
      badge={esewa ? 'eSewa' : 'Instant'}
      onBack={onBack}
      onSubmit={submit}
      hero={!esewa && (
        <div className="hero">
          <div><small>Current Khalti Balance</small><strong>{rs(wallet.balance)}</strong></div>
          <span className="reward">+{wallet.pointRate * 100}% Khalti Points</span>
        </div>
      )}
      footer={
        <button className="cta" disabled={!ready || busy}>
          {busy ? 'Sending code…' : esewa
            ? <>Transfer {netText}to eSewa <Icon name="next" /></>
            : <>Load {netText}to Khalti <Icon name="bolt" /></>}
        </button>
      }
    >
      {esewa && (
        <div className="receiver">
          <Icon name="wallet" />
          <div><small>Receiving eSewa ID</small><b>{wallet.holder} · <span className="mono">{wallet.walletId}</span></b></div>
          <Icon name="verified" />
        </div>
      )}

      <div className="grid">
        <section className="card">
          {esewa ? (
            <div className="head"><h2>1. Source SIM Number</h2>{sim && !wrongOperator && <span className="pill">{sim.operator} Prepaid</span>}</div>
          ) : (
            <div className="route">
              <span><Icon name="sim" /> {form.operator || 'Your'} SIM</span>
              <Icon name="next" />
              <span><Icon name="wallet" /> Khalti Wallet</span>
            </div>
          )}
          <label htmlFor="operator">Mobile operator</label>
          <div className="input">
            <Icon name="signal" />
            <select id="operator" value={form.operator || ''}
              onChange={(e) => { setError(''); setForm({ ...form, operator: e.target.value }); }}>
              {Object.keys(wallet.operators || {}).map((op) => (
                <option key={op} value={op}>{op} Prepaid</option>
              ))}
            </select>
          </div>
          <div className="labelrow">
            <label htmlFor="sim">{esewa ? '10-digit mobile number' : 'Mobile number'}</label>
            {!esewa && sim && !wrongOperator && <span className="mono accent">Bal: {rs(sim.balance)}</span>}
          </div>
          <div className="input">
            <Icon name={esewa ? 'sim' : 'phone'} />
            <input id="sim" inputMode="numeric" autoComplete="tel-national" value={form.sim}
              onChange={set('sim', 10)}
              placeholder={`${wallet.operators?.[form.operator]?.[0] ?? '98'}XXXXXXX`} />
          </div>
          <p className={'hint' + (simError || wrongOperator ? ' bad' : '')} role="status">{simHint}</p>
          {esewa && sim && !wrongOperator && (
            <div className="available"><span><Icon name="signal" /> Available SIM balance</span><b className="mono">{rs(sim.balance)}</b></div>
          )}
        </section>

        <section className="card">
          {esewa && <h2>2. Transfer Amount</h2>}
          <label htmlFor="amount">{esewa ? 'Amount to deduct from SIM (NPR)' : 'Amount to convert (Rs.)'}</label>
          <div className="input">
            <input id="amount" inputMode="numeric" value={form.amount} onChange={set('amount', 5)} placeholder="0" />
          </div>
          <p className={'hint' + (problem || error ? ' bad' : '')} role="status">
            {error || problem || `Min Rs. ${wallet.min} · Max Rs. ${wallet.max.toLocaleString('en-US')} daily`}
          </p>
          <div className="chips">
            {CHIPS.map((c) => (
              <button type="button" key={c} aria-pressed={amount === c}
                onClick={() => { setError(''); setForm({ ...form, amount: String(c) }); }}>
                Rs. {c.toLocaleString('en-US')}
              </button>
            ))}
          </div>
          <div className="summary">
            {esewa && <Row label="SIM balance deduction" value={rs(amount)} />}
            <Row label={`${esewa ? 'Telecom gateway' : 'Carrier'} fee (${wallet.feeRate * 100}%)`} value={(esewa ? '− ' : '') + rs(fee)} />
            {!esewa && <Row label="Khalti Points reward" value={`+${points} KP`} className="kp" />}
            {esewa && <Row label={`eSewa Points (Rs. ${wallet.flatPointsMin.toLocaleString('en-US')}+)`} value={`+${points} pts`} className="kp" />}
            <Row label={esewa ? 'Net eSewa wallet credit' : 'Credited to Khalti'} value={rs(net)} className="total" />
          </div>
        </section>
      </div>

      <p className="secure"><Icon name="lock" size={15} /> Demo only · Protected by one-time code &amp; demo PIN</p>
    </Screen>
  );
}
