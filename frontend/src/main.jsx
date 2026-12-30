import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource/mulish/latin-700.css';
import '@fontsource/mulish/latin-800.css';
import '@fontsource/instrument-sans/latin-400.css';
import '@fontsource/instrument-sans/latin-500.css';
import '@fontsource/instrument-sans/latin-600.css';
import '@fontsource/instrument-sans/latin-700.css';
import '@fontsource/jetbrains-mono/latin-500.css';
import './style.css';
import { api, rs, operatorFor } from './api.js';
import AmountScreen from './AmountScreen.jsx';
import ConfirmScreen from './ConfirmScreen.jsx';
import { Icon, Row, Screen } from './ui.jsx';

function Flow({ provider }) {
  const [wallet, setWallet] = useState(null);
  const [form, setForm] = useState({ sim: '', amount: '500' });
  const [order, setOrder] = useState(null);
  const [done, setDone] = useState(null);
  const [error, setError] = useState('');

  const load = () => api('wallet/' + provider)
    .then((w) => {
      setWallet(w);
      setForm((f) => {
        const sim = f.sim || w.walletId;
        return { ...f, sim, operator: f.operator || operatorFor(w.operators, sim) || 'NTC' };
      });
    })
    .catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const home = () => location.assign('/transfer/');
  if (error) return <p className="loading" role="alert">{error}</p>;
  if (!wallet) return <p className="loading">Loading…</p>;

  if (done) {
    return (
      <Screen title="Transfer complete" badge={provider === 'esewa' ? 'eSewa' : 'Khalti'} onBack={home}
        onSubmit={() => { setDone(null); setOrder(null); }}
        footer={<button className="cta">New transfer</button>}>
        <section className="card receipt">
          <div className="tick"><Icon name="check" size={34} /></div>
          <div className="big">{rs(done.net)}</div>
          <p>added to {wallet.holder}’s wallet</p>
          <div className="details">
            <Row label="Reference" value={<span className="mono">{done.reference}</span>} />
            <Row label="From SIM" value={<span className="mono">{done.sim}</span>} />
            <Row label="SIM deduction" value={rs(done.amount)} />
            <Row label="Fee" value={rs(done.fee)} />
            {done.points > 0 && (done.provider === 'esewa'
              ? <Row label="eSewa Points" value={`+${done.points} pts`} />
              : <Row label="Khalti Points" value={`+${done.points} KP`} />)}
            <Row label="Wallet balance now" value={rs(wallet.balance)} />
          </div>
        </section>
      </Screen>
    );
  }
  if (order) {
    return <ConfirmScreen provider={provider} wallet={wallet} order={order}
      onBack={() => setOrder(null)} onDone={(t) => { setDone(t); load(); window.scrollTo(0, 0); }} />;
  }
  return <AmountScreen provider={provider} wallet={wallet} form={form} setForm={setForm}
    onNext={(o) => { setOrder(o); window.scrollTo(0, 0); }} onBack={home} />;
}

const Chooser = () => (
  <div className="chooser">
    <h1>Mobile balance to wallet</h1>
    <p>Prototype with demo SIMs and wallets. No real money moves.</p>
    <a className="pick esewa" href="/transfer/esewa/">To eSewa <Icon name="next" /></a>
    <a className="pick khalti" href="/transfer/khalti/">To Khalti <Icon name="next" /></a>
    <a href="/checkout/">Back to checkout</a>
  </div>
);

const provider = location.pathname.match(/^\/transfer\/(esewa|khalti)\//)?.[1];
if (provider) document.body.dataset.theme = provider;
createRoot(document.getElementById('root')).render(provider ? <Flow provider={provider} /> : <Chooser />);
