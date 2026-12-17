import { useEffect } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { Database, History, LogIn, LogOut, Radar, Search, UserRound, X } from 'lucide-react';
import { number } from '../../api';
import SearchBox from '../SearchBox';
import './Layout.css';

export default function Layout({ session, askLogin, logout, error, clear, submit, busy }) {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return <div className="shell">
    <header className="top">
      <div className="wrap header-inner">
        <NavLink to="/" className="brand" dir="ltr" aria-label="ThreatLens"><Radar />ThreatLens</NavLink>
        <nav aria-label="فهرست اصلی">
          <NavLink to="/" end><Search />استعلام</NavLink>
          <NavLink to="/history"><History />تاریخچه</NavLink>
          <NavLink to="/inputs"><Database />ورودی‌ها</NavLink>
        </nav>
        {pathname !== '/' && <SearchBox compact submit={submit} busy={busy} />}
        <div className="account">
          {session.username ? <>
            <span className="account-name"><UserRound /><bdi>{session.username}</bdi></span>
            <button type="button" className="icon-btn" title="خروج از حساب" aria-label="خروج از حساب"
              onClick={logout}><LogOut /></button>
          </> : <>
            <span className="quota">{number(session.free_remaining)} استعلام رایگان</span>
            <button className="outline" type="button" onClick={() => askLogin()}><LogIn />ورود / ثبت‌نام</button>
          </>}
        </div>
      </div>
    </header>
    <main className="wrap">
      {error && <div className="error" role="alert">{error}<button onClick={clear} aria-label="بستن"><X /></button></div>}
      <Outlet />
    </main>
  </div>;
}
