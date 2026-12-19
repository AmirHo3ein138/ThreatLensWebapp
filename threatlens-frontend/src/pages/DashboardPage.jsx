import { useEffect, useState } from 'react';
import { CircleCheck, CircleMinus, LogIn, Radar } from 'lucide-react';
import { api, number } from '../api';
import SearchBox from '../components/SearchBox';
import ScanList from '../components/ScanList';
import './DashboardPage.css';

export default function DashboardPage({ session, askLogin, submit, busy }) {
  const [providers, setProviders] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    api('/providers').then(setProviders).catch(err => setError(err.message));
  }, []);
  const locked = !session.username && !session.free_remaining;
  const configured = providers.filter(p => p.configured).length;
  return <div className="home">
    <section className="lookup">
      <div className="lookup-mark"><Radar strokeWidth={1.5} /></div>
      <h1>بررسی شاخص‌های تهدید</h1>
      <p>آدرس IP، دامنه، نشانی وب یا هش فایل را وارد کنید.</p>
      <SearchBox submit={submit} busy={busy} />
      {locked ? <div className="limit-notice">سهمیهٔ سه استعلام رایگان این مرورگر یا نشانی IP تمام شده است.
        <button className="text-btn" onClick={() => askLogin({ quota: true })}><LogIn />ورود برای ادامه</button>
      </div> : <div className="formats" dir="ltr">
        {['IPv4 / IPv6', 'Domain', 'URL', 'MD5', 'SHA-1', 'SHA-256'].map(v => <span key={v}>{v}</span>)}
      </div>}
    </section>
    <ScanList recent />
    <section className="source-list">
      <div className="section-head">
        <h2>منابع اطلاعات تهدید</h2>
        {!!providers.length && <span className="muted">کلید {number(configured)} از {number(providers.length)} منبع تنظیم شده</span>}
      </div>
      {error && <p className="danger">{error}</p>}
      <div className="source-strip" dir="ltr">{providers.map(p => <div key={p.id}
        title={p.supported_types.join(', ')}>
        {p.configured ? <CircleCheck className="safe" aria-label="کلید تنظیم شده" /> : <CircleMinus aria-label="بدون کلید" />}
        {p.name}
      </div>)}</div>
    </section>
  </div>;
}
