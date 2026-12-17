import { useCallback, useEffect, useState } from 'react';
import { Check, Cloud, Database, LogIn, Network, PencilLine, Plus, Search, Trash2, X } from 'lucide-react';
import { api, number } from '../api';
import { kinds } from '../reportText';

const tabs = [
  ['asset', 'رنج‌های شبکه', Network],
  ['cloud', 'رنج‌های ابری', Cloud],
  ['ioc', 'شاخص‌ها', Database],
];
const empty = kind => ({
  kind, label: '', value: '', notes: '', protect: true, external_lookup: kind === 'cloud',
  country_code: '', isp: '',
});

export default function InputsPage({ session, askLogin, submit, busy, sync }) {
  const [items, setItems] = useState([]);
  const [group, setGroup] = useState('asset');
  const [draft, setDraft] = useState(null);
  const [deleting, setDeleting] = useState('');
  const [error, setError] = useState('');
  const [working, setWorking] = useState(false);
  const [loading, setLoading] = useState(true);

  const fail = useCallback(err => {
    if (err.status === 401) void sync();
    setError(err.status === 422 ? 'نام و مقدار را بررسی کنید. رنج باید با آدرس شروع شبکه نوشته شود.' :
      err.status === 409 ? 'این مقدار قبلاً ثبت شده است.' : err.message);
  }, [sync]);

  useEffect(() => {
    if (session.username) api('/inputs').then(setItems).catch(fail).finally(() => setLoading(false));
  }, [session.username, fail]);

  if (!session.username) return <section className="gate">
    <Database /><h1>ورودی‌های شخصی</h1>
    <p>برای ذخیرهٔ شاخص‌ها و تعریف رنج‌های شبکه و ابر شخصی وارد حساب خود شوید.</p>
    <button className="primary" onClick={() => askLogin()}><LogIn />ورود یا ساخت حساب</button>
  </section>;

  const entries = items.filter(item => group === 'asset' ? !['cloud', 'ioc'].includes(item.kind) : item.kind === group);
  const change = (key, value) => setDraft({ ...draft, [key]: value });

  async function save(event) {
    event.preventDefault();
    setWorking(true);
    setError('');
    try {
      const { id, ...body } = draft;
      const result = await api('/inputs' + (id ? '/' + id : ''), { method: id ? 'PUT' : 'POST', body });
      setItems([result, ...items.filter(item => item.id !== result.id)]);
      setDraft(null);
    } catch (err) { fail(err); }
    finally { setWorking(false); }
  }

  async function remove(id) {
    setWorking(true);
    setError('');
    try {
      await api('/inputs/' + id, { method: 'DELETE' });
      setItems(items.filter(item => item.id !== id));
      setDeleting('');
    } catch (err) { fail(err); }
    finally { setWorking(false); }
  }

  return <div className="page inputs">
    <h1>ورودی‌های شخصی</h1>
    <p className="muted">این اطلاعات فقط در حساب شما و در گزارش‌های جدید اعمال می‌شوند.</p>
    <div className="tabs">
      {tabs.map(([id, name, Icon]) => <button key={id} disabled={working} aria-pressed={group === id}
        onClick={() => { setGroup(id); setError(''); setDraft(null); setDeleting(''); }}><Icon />{name}</button>)}
    </div>
    <div className="section-head">
      <h2>{tabs.find(tab => tab[0] === group)[1]}<span className="counter">{number(entries.length)}</span></h2>
      {!draft && <button className="primary" disabled={loading} onClick={() => {
        setDraft(empty(group)); setDeleting(''); setError('');
      }}><Plus />{group === 'ioc' ? 'افزودن شاخص' : 'افزودن رنج'}</button>}
    </div>
    {group === 'cloud' && <p className="info">این رنج‌ها در کنار فهرست‌های رسمی سرویس‌های ابری بررسی می‌شوند.</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {draft && <form className="input-editor" onSubmit={save}>
      <div className="section-head">
        <h3>{draft.id ? 'ویرایش ورودی' : 'ورودی جدید'}</h3>
        <button type="button" className="icon-btn" disabled={working} aria-label="انصراف" onClick={() => setDraft(null)}><X /></button>
      </div>
      <div className="fields">
        <label>نام<input value={draft.label} onChange={e => change('label', e.target.value)}
          required maxLength={100} placeholder={group === 'cloud' ? 'ابر خصوصی تهران' : 'نام دلخواه'} /></label>
        <label>{group === 'ioc' ? 'شاخص' : 'رنج IPv4 یا IPv6 با پیشوند CIDR'}
          <input value={draft.value} dir="ltr" required maxLength={8192} spellCheck="false"
            onChange={e => change('value', e.target.value)} placeholder={group === 'ioc' ? 'example.org' : '10.20.0.0/16'} />
        </label>
        {group === 'asset' && <>
          <label>نوع رنج<select value={draft.kind} onChange={e => change('kind', e.target.value)}>
            {['asset', 'internal', 'critical', 'apn'].map(kind => <option value={kind} key={kind}>{kinds[kind]}</option>)}
          </select></label>
          <label>کد کشور<input value={draft.country_code} dir="ltr" maxLength={2} placeholder="IR"
            pattern="[A-Za-z]{2}" onChange={e => change('country_code', e.target.value.toUpperCase())} /></label>
          <label>ارائه‌دهندهٔ اینترنت<input value={draft.isp} maxLength={100} onChange={e => change('isp', e.target.value)} /></label>
        </>}
        <label>یادداشت<input value={draft.notes} maxLength={500} onChange={e => change('notes', e.target.value)} /></label>
      </div>
      {group !== 'ioc' && <div className="checks">
        <label><input type="checkbox" checked={draft.protect} onChange={e => change('protect', e.target.checked)} />دارایی محافظت‌شده</label>
        <label><input type="checkbox" checked={draft.external_lookup}
          onChange={e => change('external_lookup', e.target.checked)} />اجازهٔ استعلام خارجی برای آدرس عمومی</label>
      </div>}
      <div className="actions">
        <button className="primary" disabled={working}><Check />ذخیره</button>
        <button type="button" className="text-btn" disabled={working} onClick={() => setDraft(null)}>انصراف</button>
      </div>
    </form>}
    {!entries.length && !draft && !loading && !error && <p className="empty">هنوز موردی در این بخش ثبت نکرده‌اید.</p>}
    {entries.map(item => <article key={item.id} className="input-row">
      <div><strong>{item.label}</strong><small>{kinds[item.kind]}</small></div>
      <bdi className="code" dir="ltr">{item.value}</bdi>
      <div className="input-notes">
        {group !== 'ioc' && <small>{item.external_lookup ? 'استعلام خارجی مجاز' : 'فقط بررسی محلی'}{item.protect && ' · محافظت‌شده'}</small>}
        {item.notes && <span>{item.notes}</span>}
      </div>
      <div className="actions">
        {deleting === item.id ? <>
          <span>حذف شود؟</span><button className="danger" disabled={working} onClick={() => remove(item.id)}>حذف</button>
          <button disabled={working} onClick={() => setDeleting('')}>انصراف</button>
        </> : <>
          {group === 'ioc' && <button className="text-btn" disabled={busy || working} onClick={() => submit(item.value)}><Search />بررسی</button>}
          <button className="icon-btn" aria-label={'ویرایش ' + item.label} disabled={working} onClick={() => {
            setDraft(item); setDeleting(''); setError(''); window.scrollTo(0, 0);
          }}><PencilLine /></button>
          <button className="icon-btn" aria-label={'حذف ' + item.label} disabled={working} onClick={() => {
            setDraft(null); setDeleting(item.id);
          }}><Trash2 /></button>
        </>}
      </div>
    </article>)}
  </div>;
}
