import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Clock3, History, LoaderCircle, Search } from 'lucide-react';
import { api, date, number, outcome, types } from '../api';

export default function ScanList({ recent = false }) {
  const size = recent ? 5 : 15;
  const [offset, setOffset] = useState(0);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function run() {
      try {
        const params = new URLSearchParams({ q: query.trim(), limit: size, offset });
        const data = await api('/scans?' + params, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setError('');
        setPage(data);
        if (data.items.some(item => ['queued', 'running'].includes(item.status))) {
          timer = setTimeout(run, 2500);
        }
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message);
      }
    }
    const debounce = setTimeout(run, query ? 250 : 0);
    return () => { controller.abort(); clearTimeout(debounce); clearTimeout(timer); };
  }, [offset, query, retry, size]);

  return <section className="scan-list">
    <div className="section-head">
      <h2><History />{recent ? 'آخرین بررسی‌ها' : 'استعلام‌های من'}
        {page && <span className="counter">{number(page.total)}</span>}</h2>
      {recent ? <Link className="text-btn" to="/history">مشاهدهٔ همه <ChevronLeft /></Link>
        : <label className="filter"><Search />
          <input type="search" dir="auto" aria-label="جست‌وجو در تاریخچه" placeholder="جست‌وجو در تاریخچه"
            value={query} onChange={event => { setOffset(0); setPage(null); setQuery(event.target.value); }} />
        </label>}
    </div>
    {error ? <div className="empty" role="alert">{error}
      <button className="text-btn" onClick={() => setRetry(retry + 1)}>تلاش دوباره</button></div>
      : !page ? <div className="empty"><LoaderCircle className="spin" /></div>
      : page.items.length === 0 ? <div className="empty">
        <Clock3 size={24} />{query ? 'نتیجه‌ای برای این عبارت پیدا نشد.' : 'هنوز استعلامی ثبت نشده است.'}
        {!recent && !query && <Link className="text-btn" to="/">بررسی اولین شاخص</Link>}
      </div> : <>
        <div className="row scan-head"><span>شاخص</span><span>نوع</span><span>نتیجه</span>
          <span>امتیاز</span><span>زمان استعلام</span><span /></div>
        {page.items.map(item => {
          const [name, tone] = outcome(item);
          return <Link key={item.id} to={'/history/' + item.id} className="row scan-row">
            <bdi dir="ltr" className="code ellipsis" title={item.ioc}>{item.ioc}</bdi>
            <span className="muted type">{types[item.ioc_type]}</span>
            <span className={'verdict ' + tone}>{name}</span>
            <span className="number">{item.score == null ? '—' : number(item.score)}</span>
            <span className="muted time">{date(item.submitted_at)}{item.reused && <span className="cache-note">از کش</span>}</span>
            <ChevronLeft className="caret" />
          </Link>;
        })}
        {!recent && page.total > size && <div className="pagination">
          <button disabled={!offset} onClick={() => setOffset(offset - size)}><ChevronRight />قبلی</button>
          <span>صفحهٔ {number(offset / size + 1)} از {number(Math.ceil(page.total / size))}</span>
          <button disabled={offset + size >= page.total} onClick={() => setOffset(offset + size)}>بعدی<ChevronLeft /></button>
        </div>}
      </>}
  </section>;
}
