import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowRight, Check, ChevronDown, CircleAlert, CircleCheck, CircleHelp, CircleMinus,
  Clock3, Copy, Download, Fingerprint, Globe2, History, Info, LoaderCircle,
  Network, RotateCw, ShieldAlert,
} from 'lucide-react';
import { api, date, number, outcome, types } from '../api';
import { advice, category, cloudName, kinds, warning } from '../reportText';
import './ResultDetailPage.css';

const states = {
  MALICIOUS: ['مخرب', 'danger', CircleAlert],
  SUSPICIOUS: ['مشکوک', 'warn', CircleAlert],
  FOUND: ['سابقه دارد', 'warn', CircleAlert],
  NO_HIT: ['بدون نشانهٔ تهدید', 'safe', CircleCheck],
  NOT_FOUND: ['سابقه‌ای پیدا نشد', 'safe', CircleCheck],
  ERROR: ['خطای منبع', 'danger', CircleAlert],
  SKIPPED: ['بررسی نشد', 'dim', CircleMinus],
  UNSUPPORTED: ['پشتیبانی نمی‌شود', 'dim', CircleHelp],
};
const reasons = {
  unconfigured: 'کلید تنظیم نشده', local_policy: 'سیاست محلی', offline: 'حالت آفلاین',
  rate_limited: 'محدودیت درخواست', timeout: 'پایان مهلت پاسخ', network: 'خطای اتصال',
  authentication: 'خطای اعتبارسنجی کلید', invalid_response: 'پاسخ نامعتبر', http_error: 'خطای سرویس',
};
const tabs = [
  ['detection', 'تشخیص'], ['details', 'جزئیات'], ['network', 'اطلاعات شبکه'],
  ['score', 'امتیازدهی'], ['actions', 'توصیه‌ها'],
];

function Pairs({ rows }) {
  return <dl className="pairs">{rows.map(([key, value]) => <div key={key}>
    <dt>{key}</dt><dd dir="auto">{value == null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd>
  </div>)}</dl>;
}

function Evidence({ result }) {
  const [label, tone, Icon] = states[result.verdict] || states.UNSUPPORTED;
  const evidence = result.evidence;
  let description = reasons[result.error_code] || label;
  if (result.provider === 'VirusTotal' && evidence.total) {
    description = number(evidence.malicious) + ' تشخیص مخرب از ' + number(evidence.total);
  } else if (result.provider === 'AbuseIPDB' && evidence.reports != null) {
    description = number(evidence.reports) + ' گزارش · امتیاز ' + number(evidence.abuse_score);
  }
  return <details className="provider">
    <summary>
      <bdi dir="ltr">{result.provider}</bdi>
      <span className={tone}><Icon />{description}</span>
      <ChevronDown className="toggle" />
    </summary>
    <div className="provider-detail">
      {!reasons[result.error_code] && <><strong>شرح اصلی منبع</strong><p dir="auto">{result.details}</p></>}
      <Pairs rows={[
        ['وضعیت', label], ['زمان دریافت', date(result.fetched_at)],
        ...(result.observed_at ? [['زمان مشاهده', date(result.observed_at)]] : []),
        ...Object.entries(evidence),
      ]} />
    </div>
  </details>;
}

function Detection({ report }) {
  const { assessment, context, results } = report;
  const counts = assessment.coverage;
  return <>
    <div className="summary-strip">
      <div><strong>وضعیت شاخص</strong><span className={outcome(assessment)[1]}>{outcome(assessment)[0]}</span></div>
      <div><strong>پوشش منابع</strong><span className="tag">{number(counts.successful)} از {number(counts.applicable)}</span></div>
      <div><strong>زیرساخت</strong>{context.infrastructure.length ?
        context.infrastructure.map(name => <bdi dir="auto" className="tag" key={name}>{cloudName(name)}</bdi>)
        : <span className="muted">نامشخص</span>}</div>
    </div>
    <div className="section-head table-head">
      <h2>نتیجهٔ بررسی منابع <Info /></h2>
      <span className="muted">{number(counts.errors)} خطا · {number(counts.skipped)} بررسی‌نشده</span>
    </div>
    <div className="provider-table">
      {results.map(result => <Evidence key={result.provider} result={result} />)}
      {!results.length && <p className="empty">برای این نوع شاخص منبعی در دسترس نیست.</p>}
    </div>
  </>;
}

function NetworkContext({ context }) {
  const org = context.organization;
  return <>
    <Pairs rows={[
      ['آدرس', context.address], ['نوع شبکه', category(context.category)], ['کشور', context.country_code],
      ['ارائه‌دهندهٔ اینترنت', context.isp], ['شمارهٔ سامانهٔ خودگردان', context.asn],
      ['استعلام خارجی', context.external_allowed ? 'مجاز' : 'غیرفعال'],
      ['دارایی محافظت‌شده', context.protected ? 'بله' : 'خیر'],
      ['زیرساخت‌های ابری', context.infrastructure.map(cloudName).join('، ') || '—'],
      ...(org ? [['رنج سازمانی', org.cidr], ['نام دارایی', org.label], ['نوع دارایی', kinds[org.kind] || org.kind],
        ['یادداشت', org.notes || '—']] : []),
    ]} />
    {context.metadata.personal_clouds?.map(item => <p key={item.cidr} className="info">
      {item.label} · <bdi>{item.cidr}</bdi> {item.notes}
    </p>)}
    {context.warnings.length > 0 && <><h3>ملاحظات شبکه</h3>
      <ul className="advice">{context.warnings.map((item, index) => <li key={index} dir="auto">{warning(item)}</li>)}</ul></>}
    {context.metadata.whois?.data && <><h3>اطلاعات ثبت دامنه</h3>
      <Pairs rows={Object.entries(context.metadata.whois.data)} /></>}
  </>;
}

function Report({ job, busy, submit, session, askLogin }) {
  const { report } = job;
  const { assessment, context, results } = report;
  const counts = assessment.coverage;
  const [tab, setTab] = useState('detection');
  const [copy, setCopy] = useState('');
  const [label, tone] = outcome(job);
  const vt = results.find(item => item.provider === 'VirusTotal' && item.evidence.total)?.evidence;
  const flagged = vt ? vt.malicious : counts.positive;
  const total = vt ? vt.total : counts.successful;
  const numerator = total ? number(flagged) : '—';
  const FileIcon = context.address ? Network : report.ioc_type.startsWith('SHA') ||
    report.ioc_type === 'MD5' ? Fingerprint : Globe2;
  const StatusIcon = tone === 'safe' ? CircleCheck : tone === 'dim' ? CircleHelp : CircleAlert;
  const info = vt ? number(flagged) + ' از ' + number(total) + ' موتور در VirusTotal این شاخص را مخرب تشخیص دادند'
    : total ? number(flagged) + ' از ' + number(total) + ' منبع پاسخ‌دهنده نشانهٔ تهدید گزارش کردند'
    : context.external_allowed ? 'هیچ منبعی پاسخ قابل ارزیابی نداد' : 'این شاخص فقط به‌صورت محلی بررسی شد';
  const locked = !session.username && !session.free_remaining;
  const cacheText = 'این نتیجه از کش مشترک ۲۴ ساعته خوانده شده است.';

  async function copyIoc() {
    try { await navigator.clipboard.writeText(report.ioc); setCopy('done'); }
    catch { setCopy('failed'); }
    setTimeout(() => setCopy(''), 2500);
  }

  return <article className="result">
    <div className="report-overview">
      <aside className={'report-ring ' + tone}>
        <div className="gauge">
          <svg viewBox="0 0 120 120" aria-hidden="true">
            <circle className="track" cx="60" cy="60" r="52" />
            <circle cx="60" cy="60" r="52" transform="rotate(-90 60 60)" pathLength="100"
              strokeDasharray={total && flagged ? (flagged / total * 100) + ' 100' : '0 100'}
              strokeLinecap={flagged ? 'round' : 'butt'} />
          </svg>
          <div className="gauge-value"><strong>{numerator}</strong><span dir="ltr">/ {total ? number(total) : '—'}</span></div>
        </div>
        <div className="gauge-label">{vt ? 'تشخیص مخرب در VirusTotal' : 'منابع دارای شواهد تهدید'}</div>
      </aside>

      <section className="report-card">
        <div className="report-top">
          <h1 className={tone}><StatusIcon />{info}</h1>
          <div className="actions">
            <button disabled={busy} onClick={() => submit(report.ioc)}><RotateCw />بررسی دوباره</button>
            <details className="downloads">
              <summary><Download />گزارش<ChevronDown /></summary>
              <div>{['json', 'txt'].map(format => <a key={format}
                href={'/api/scans/' + job.id + '/export?format=' + format} download>
                دریافت {format.toUpperCase()}</a>)}</div>
            </details>
          </div>
        </div>
        <div className="report-data">
          <div className="type-icon"><FileIcon /><bdi>{types[report.ioc_type]}</bdi></div>
          <div className="identity">
            <div className="ioc-line">
              <bdi dir="ltr" className="code">{report.ioc}</bdi>
              <button onClick={copyIoc} aria-label="کپی شاخص" title="کپی شاخص" className="icon-btn">
                {copy === 'done' ? <Check /> : <Copy />}</button>
            </div>
            {copy === 'failed' && <small>برای کپی، متن شاخص را انتخاب کنید.</small>}
            <div className="tags"><span className={'tag ' + tone}>{label}</span>
              {context.organization && <span className="tag">{context.organization.label}</span>}
              {context.protected && <span className="tag">محافظت‌شده</span>}
              {report.reused && <span className="tag cyan"><Clock3 />نتیجهٔ ذخیره‌شده</span>}
            </div>
          </div>
          <div className="stat"><span>امتیاز شواهد</span>
            <strong dir="ltr">{assessment.score == null ? '—' : number(assessment.score) + ' / ۱۰۰'}</strong></div>
          <div className="stat"><span>زمان آخرین تحلیل</span><strong>{date(report.created_at)}</strong></div>
        </div>
      </section>
    </div>

    <nav className="tabs" aria-label="بخش‌های گزارش">
      {tabs.map(([key, title]) => <button key={key} aria-pressed={tab === key}
        onClick={() => setTab(key)}>{title}</button>)}
    </nav>
    <div className="report-info info">
      <div><Info />{locked ? 'سهمیهٔ سه استعلام رایگان این مرورگر یا نشانی IP تمام شده است. برای استعلام بعدی وارد شوید.' :
        report.reused ? cacheText : !context.external_allowed ? 'طبق سیاست شبکه، آدرس برای منابع خارجی ارسال نشده است.' :
        counts.successful < counts.applicable ? 'پوشش منابع کامل نیست. نبود شواهد به معنی بی‌خطر بودن شاخص نیست.' :
        'این امتیاز از شواهد منابع به دست آمده و احتمال آماری مخرب بودن نیست.'}</div>
      {locked ? <button className="text-btn" onClick={() => askLogin({ quota: true })}>ورود / ثبت‌نام</button>
        : <Link to="/history"><History />تاریخچهٔ جست‌وجو</Link>}
    </div>

    {tab === 'detection' && <Detection report={report} />}
    {tab === 'details' && <Pairs rows={[
      ['شاخص', report.ioc], ['نوع', types[report.ioc_type]], ['زمان استعلام شما', date(job.submitted_at)],
      ['زمان جمع‌آوری شواهد', date(report.created_at)], ['منشأ گزارش', report.reused ? 'کش مشترک ۲۴ ساعته' : 'تحلیل موتور'],
      ['زمان پردازش تحلیل', number(report.elapsed_seconds) + ' ثانیه'], ['نسخهٔ موتور', report.version],
      ['شناسهٔ استعلام', job.id],
    ]} />}
    {tab === 'network' && <NetworkContext context={context} />}
    {tab === 'score' && <>
      <Pairs rows={[[ 'سیاست امتیازدهی', assessment.policy_version], ['امتیاز شواهد', assessment.score == null ? '—' : number(assessment.score)],
        ['پوشش', number(counts.percent) + '٪']]} />
      <h3>سهم منابع پیش از ترکیب امتیازها</h3>
      <Pairs rows={assessment.contributions.map(item => [item.provider, number(item.points)])} />
    </>}
    {tab === 'actions' && <>
      <h3>توصیه‌های موتور تحلیل</h3>
      <ol className="advice">{assessment.recommendations.map((text, index) => <li key={index} dir="auto">{advice(text)}</li>)}</ol>
    </>}
  </article>;
}

export default function ResultDetailPage(props) {
  const { id } = useParams();
  return <Job key={id} id={id} {...props} />;
}

function Job({ id, ...props }) {
  const [job, setJob] = useState(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let timer;
    const controller = new AbortController();
    async function poll() {
      try {
        const next = await api('/scans/' + encodeURIComponent(id), { signal: controller.signal });
        if (controller.signal.aborted) return;
        setJob(next);
        if (['queued','running'].includes(next.status)) timer = setTimeout(poll, 1200);
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message);
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, retry]);

  if (job?.id === id && job.report) return <Report key={id} job={job} {...props} />;
  const failed = error || ['failed', 'interrupted'].includes(job?.status);
  return <div className="pending" role="status">
    {failed ? <ShieldAlert className="warn" size={40} /> : <LoaderCircle className="spin" size={38} />}
    <h2>{error || (job ? outcome(job)[0] : 'دریافت گزارش')}</h2>
    {job && <bdi className="code" dir="ltr">{job.ioc}</bdi>}
    {error && <button className="text-btn" onClick={() => { setError(''); setRetry(retry + 1); }}>تلاش دوباره</button>}
    {failed && !error && <button className="primary" onClick={() => props.submit(job.ioc)}>استعلام جدید</button>}
    <Link className="text-btn" to="/"><ArrowRight />بازگشت به استعلام</Link>
  </div>;
}
