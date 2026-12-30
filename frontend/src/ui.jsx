const PATHS = {
  back: 'M19 12H5M11 6l-6 6 6 6',
  next: 'M5 12h14M13 6l6 6-6 6',
  wallet: 'M4 7h14a2 2 0 012 2v9a2 2 0 01-2 2H4zM4 7V6a2 2 0 012-2h10v3M16 13.5h.5',
  sim: 'M6 3h8l4 4v14H6zM9 12h6v6H9zM12 12v6',
  phone: 'M7 3h10v18H7zM11 18h2',
  lock: 'M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 017 0v3',
  signal: 'M12 12h.01M8.5 15.5a5 5 0 010-7M15.5 8.5a5 5 0 010 7M5.5 18.5a9 9 0 010-13M18.5 5.5a9 9 0 010 13',
  verified: 'M12 3l2.2 1.8 2.8-.2.8 2.7 2.4 1.600-1 2.700 1 2.700-2.400 1.600-.8 2.700-2.800-.2L12 21l-2.200-1.800-2.800.2-.8-2.700-2.400-1.600 1-2.700-1-2.700 2.400-1.600.8-2.700 2.800.2zM8.5 12l2.500 2.500 4.500-5',
  bolt: 'M13 3L5 14h6l-1 7 8-11h-6z',
  check: 'M5 12.5l4.500 4.500L19 7.500',
};

export const Icon = ({ name, size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={PATHS[name]} />
  </svg>
);

export const Row = ({ label, value, className = '' }) => (
  <div className={'row ' + className}><span>{label}</span><b>{value}</b></div>
);

export function Screen({ title, subtitle, badge, onBack, hero, footer, onSubmit, children }) {
  return (
    <form className="screen" noValidate onSubmit={(e) => { e.preventDefault(); onSubmit?.(); }}>
      <header className="top">
        <div className="bar">
          <button type="button" className="back" onClick={onBack} aria-label="Back"><Icon name="back" /></button>
          <div className="titles"><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>
          <span className="pill">{badge}</span>
        </div>
        {hero}
      </header>
      <p className="demo">Prototype · not affiliated with eSewa or Khalti · no real money</p>
      <main>{children}</main>
      <footer className="bottom">{footer}</footer>
    </form>
  );
}
