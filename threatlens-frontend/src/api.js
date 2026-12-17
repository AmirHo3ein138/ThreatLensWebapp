const messages = {
  401: 'برای ادامه وارد حساب خود شوید.',
  403: 'درخواست از این نشانی مجاز نیست.',
  404: 'این مورد پیدا نشد یا به حساب شما تعلق ندارد.',
  409: 'این مورد قبلاً ثبت شده است.',
  422: 'اطلاعات واردشده را بررسی کنید.',
  429: 'لطفاً کمی صبر کنید و دوباره تلاش کنید.',
};

export async function api(path, { method = 'GET', body, signal, headers } = {}) {
  let response;
  try {
    response = await fetch('/api' + path, {
      method, credentials: 'same-origin', cache: 'no-store',
      ...(body && { headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body) }),
      signal: signal || AbortSignal.timeout(20000),
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('ارتباط با سرور برقرار نشد. اتصال را بررسی و دوباره تلاش کنید.');
  }
  if (!response.ok) {
    const error = new Error(messages[response.status] || 'خطایی در دریافت اطلاعات رخ داد.');
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

export const number = value => new Intl.NumberFormat('fa-IR').format(value);
export const date = value => value ? new Intl.DateTimeFormat('fa-IR', {
  dateStyle: 'medium', timeStyle: 'short',
}).format(new Date(value)) : '—';

export const verdicts = {
  HIGH_RISK: ['پرخطر', 'danger'],
  SUSPICIOUS: ['مشکوک', 'warn'],
  NO_KNOWN_THREAT: ['بدون تهدید شناخته‌شده', 'safe'],
  INCONCLUSIVE: ['شواهد ناکافی', 'warn'],
  UNKNOWN: ['نامشخص', 'dim'],
};
export function outcome(job) {
  return verdicts[job.verdict] || {
    queued: ['در صف', 'blue'], running: ['در حال بررسی', 'blue'],
    failed: ['خطای بررسی', 'danger'], interrupted: ['متوقف شده', 'warn'],
  }[job.status] || verdicts.UNKNOWN;
}

export const types = {
  Domain: 'دامنه', URL: 'نشانی وب', IPv4: 'IPv4', IPv6: 'IPv6',
  MD5: 'MD5', SHA1: 'SHA-1', SHA256: 'SHA-256',
};
