import { useState } from 'react';
import { ArrowLeft, LoaderCircle, Search } from 'lucide-react';

export default function SearchBox({ compact = false, submit, busy }) {
  const [value, setValue] = useState('');
  return <form className={'search-box' + (compact ? ' compact' : '')} role="search"
    onSubmit={event => { event.preventDefault(); void submit(value); }}>
    <div className="query">
      <Search />
      <input aria-label="شاخص مورد بررسی" type="text" dir="ltr" maxLength={8192}
        placeholder={compact ? 'جست‌وجوی شاخص…' : 'IP, Domain, URL, MD5, SHA-1, SHA-256'}
        spellCheck="false" autoComplete="off" required value={value}
        onChange={event => setValue(event.target.value)} />
    </div>
    <button className="primary" disabled={busy || !value.trim()} aria-label="بررسی شاخص">
      {!compact && 'بررسی شاخص'}{busy ? <LoaderCircle className="spin" /> : <ArrowLeft />}
    </button>
  </form>;
}
