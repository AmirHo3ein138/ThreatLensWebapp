import { useCallback, useEffect, useRef, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { LoaderCircle, Radar } from 'lucide-react';
import Layout from './components/layout/Layout';
import LoginDialog from './components/LoginDialog';
import DashboardPage from './pages/DashboardPage';
import HistoryPage from './pages/HistoryPage';
import ResultDetailPage from './pages/ResultDetailPage';
import InputsPage from './pages/InputsPage';
import { api } from './api';

let initialSession;
function Workspace() {
  const navigate = useNavigate();
  const [session, setSession] = useState(null);
  const [error, setError] = useState('');
  const [login, setLogin] = useState(null);
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  const channel = useRef(null);

  const sync = useCallback(async () => {
    try {
      const current = await api('/session');
      setSession(current);
      setError('');
      return current;
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    // Share the first bootstrap request across React's development re-mount.
    initialSession ??= api('/session');
    initialSession.then(setSession).catch(err => setError(err.message));
    const bus = new BroadcastChannel('threatlens-identity');
    channel.current = bus;
    bus.onmessage = event => {
      if (event.data === 'identity') window.location.reload();
      else void sync();
    };
    const restore = event => {
      if (event.persisted) window.location.reload();
    };
    window.addEventListener('pageshow', restore);
    window.addEventListener('focus', sync);
    return () => {
      bus.close();
      window.removeEventListener('pageshow', restore);
      window.removeEventListener('focus', sync);
    };
  }, [sync]);

  function askLogin(options = {}) {
    setError('');
    setLogin(options);
  }

  async function submit(raw, current = session) {
    const ioc = raw.trim();
    if (sending.current || !ioc) return;
    if (!current.username && !current.free_remaining) {
      askLogin({ ioc, quota: true });
      return;
    }
    sending.current = true;
    setBusy(true);
    setError('');
    try {
      const job = await api('/scans', {
        method: 'POST', body: { ioc }, headers: { 'X-ThreatLens-Account': current.username || '' },
      });
      navigate('/history/' + job.id);
      await sync();
      channel.current?.postMessage('scan');
    } catch (err) {
      if (err.status === 401) {
        const latest = await sync();
        if (latest?.username || current.username) {
          setError('نشست حساب تغییر کرده است. قبل از استعلام دوباره حساب خود را بررسی کنید.');
          if (latest && !latest.username) setLogin({});
        } else if (latest?.free_remaining) {
          setError('برای استعلام رایگان، کوکی‌های مرورگر را فعال کنید و دوباره تلاش کنید.');
        } else if (latest) askLogin({ ioc, quota: true });
      } else {
        setError(err.status === 422 ? 'شاخص معتبر وارد کنید. نشانی وب نباید شامل رمز یا توکن باشد.' : err.message);
      }
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  function signedIn(current) {
    setSession(current);
    setLogin(null);
    channel.current?.postMessage('identity');
    if (login.ioc) void submit(login.ioc, current);
  }

  async function logout() {
    try {
      const current = await api('/auth/logout', { method: 'POST' });
      setSession(current);
      setError('');
      navigate('/', { replace: true });
      channel.current?.postMessage('identity');
    } catch (err) { setError(err.message); }
  }

  if (!session) return <div className="pending">
    <Radar size={42} />
    {error ? <><p>{error}</p><button className="primary" onClick={sync}>تلاش دوباره</button></>
      : <LoaderCircle className="spin" size={20} />}
  </div>;

  const actions = { session, askLogin, submit, busy, sync };
  return <>
    <Routes key={session.username || ''}>
      <Route element={<Layout {...actions} logout={logout} error={error} clear={() => setError('')} />}>
        <Route index element={<DashboardPage {...actions} />} />
        <Route path="/check" element={<Navigate to="/" replace />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/history/:id" element={<ResultDetailPage {...actions} />} />
        <Route path="/inputs" element={<InputsPage {...actions} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
    {login && <LoginDialog quota={login.quota} close={() => setLogin(null)} done={signedIn} />}
  </>;
}

export default function App() {
  return <BrowserRouter><Workspace /></BrowserRouter>;
}
