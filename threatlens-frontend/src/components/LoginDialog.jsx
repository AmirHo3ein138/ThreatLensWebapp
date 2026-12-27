import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, LoaderCircle, Radar, X } from 'lucide-react';
import { api } from '../api';

export default function LoginDialog({ quota, done, close }) {
  const dialog = useRef(null);
  const [register, setRegister] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    return () => element.close();
  }, []);

  async function send(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.currentTarget));
    setError('');
    setBusy(true);
    try {
      const current = await api(register ? '/auth/register' : '/auth/login', { method: 'POST', body });
      done(current);
    } catch (err) {
      setError(({
        401: 'نام کاربری یا رمز عبور اشتباه است.',
        409: 'این نام کاربری قبلاً ثبت شده است.',
        422: 'نام کاربری و طول رمز عبور را بررسی کنید.',
      })[err.status] || err.message);
    } finally { setBusy(false); }
  }

  return <dialog ref={dialog} className="login-dialog" aria-labelledby="dialog-title"
    onCancel={event => { event.preventDefault(); if (!busy) close(); }}>
    <div className="dialog-head">
      <span className="brand" dir="ltr"><Radar />ThreatLens</span>
      <button className="icon-btn" onClick={close} disabled={busy} aria-label="بستن"><X /></button>
    </div>
    <form onSubmit={send} className="stack">
      <h2 id="dialog-title">{register ? 'ساخت حساب کاربری' : 'ورود به حساب کاربری'}</h2>
      {quota && <p className="info">سهمیهٔ سه استعلام رایگان این مرورگر یا نشانی IP تمام شده است. برای ادامه وارد شوید یا حساب بسازید.</p>}
      <p className="muted">استعلام‌های مهمان این مرورگر پس از ورود به تاریخچهٔ حساب اضافه می‌شوند.</p>
      <label>نام کاربری
        <input name="username" dir="ltr" autoComplete="username" required minLength={3}
          pattern="[a-zA-Z0-9][a-zA-Z0-9_.\-]{2,39}" maxLength={40} placeholder="analyst01" />
        <small>۳ تا ۴۰ نویسه، با حرف انگلیسی یا عدد شروع شود.</small>
      </label>
      <label>رمز عبور
        <input type="password" dir="ltr" name="password" minLength={8} maxLength={128}
          autoComplete={register ? 'new-password' : 'current-password'} required />
        <small>حداقل ۸ نویسه</small>
      </label>
      {error && <p role="alert" className="danger">{error}</p>}
      <button className="primary" disabled={busy}>{register ? 'ساخت حساب و ورود' : 'ورود'}
        {busy ? <LoaderCircle className="spin" /> : <ArrowLeft />}</button>
      <button type="button" className="text-btn" disabled={busy}
        onClick={() => { setRegister(!register); setError(''); }}>
        {register ? 'حساب دارید؟ وارد شوید' : 'حساب ندارید؟ ثبت‌نام کنید'}
      </button>
    </form>
  </dialog>;
}
