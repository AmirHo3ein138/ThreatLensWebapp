// Translate the engine's English report vocabulary at the presentation boundary.
// Retain unfamiliar messages verbatim so new evidence is never silently discarded.
const categories = {
  public: 'عمومی', private: 'خصوصی', loopback: 'بازگشت محلی', unspecified: 'تعیین‌نشده',
  multicast: 'چندپخشی', link_local: 'محلی پیوند', apipa: 'آدرس خودکار محلی',
  shared_cgnat: 'اشتراکی اپراتور (CGNAT)', documentation_or_benchmark: 'ویژهٔ مستندات و آزمون',
  limited_broadcast: 'پخشی محدود', directed_broadcast: 'پخشی مستقیم',
  non_global: 'غیرعمومی', reserved: 'رزروشده', not_applicable: 'کاربرد ندارد',
};

export const kinds = {
  asset: 'دارایی سازمان', internal: 'شبکهٔ داخلی', apn: 'شبکهٔ APN',
  critical: 'دارایی حیاتی', cloud: 'ابر شخصی', ioc: 'شاخص ذخیره‌شده',
};

export function category(value) {
  return value?.startsWith('ipv4_mapped:')
    ? 'IPv4 نگاشت‌شده در IPv6، ' + category(value.slice(12)) : categories[value] || value;
}

export const cloudName = value => value.replace(/^Custom: /, 'ابر شخصی · ');

const guidance = [
  ['Use internal SIEM/EDR', 'استعلام خارجی انجام نشد. رخدادهای SIEM و EDR، سوابق DHCP، NAT و APN و فهرست دارایی‌ها را بررسی کنید.'],
  ['Organization asset:', 'مالک دارایی سازمانی، نگاشت‌های APN و NAT و زمان رخداد را با اطلاعات تهدید تطبیق دهید.'],
  ['Do not block the ArvanCloud', 'این آدرس اشتراکی ابر آروان را مسدود نکنید. دامنه، نشانی وب، برنامه و میزبان‌های درگیر را بررسی کنید.'],
  ['Do not block this protected', 'این آدرس محافظت‌شده را مسدود نکنید. برای مهار محدود رخداد با مالک سرویس هماهنگ کنید.'],
  ['Iranian ISP:', 'شبکه متعلق به یک ارائه‌دهندهٔ ایرانی است. اثر تصمیم بر مشترکان و سرویس‌های داخلی را بررسی کنید.'],
  ['Quarantine matching files', 'فایل‌های منطبق را قرنطینه و میزبان‌ها را بررسی کنید. پس از تأیید، مسدودسازی هش در EDR را در نظر بگیرید.'],
  ['Block this IP', 'طبق فرایند رسیدگی به رخداد برای مسدودسازی این آدرس اقدام کنید. عضویت در ابر یا CDN خارجی به‌تنهایی مجوز عبور نیست.'],
  ['Block the specific', 'طبق فرایند رسیدگی به رخداد، دامنه یا نشانی مشخص را مسدود و میزبان‌های درگیر را بررسی کنید.'],
  ['Search historical', 'لاگ‌های گذشته را جست‌وجو و شاخص را با فعالیت فعلی مقایسه کنید.'],
  ['Record evidence', 'شواهد را ثبت و رخداد را به سطح بالاتر ارجاع دهید.'],
  ['Investigate the positive', 'شواهد تهدید را دستی بررسی کنید و زمان رخدادها و دارایی‌های درگیر را تطبیق دهید.'],
  ['Monitor related', 'فعالیت‌های مرتبط را زیر نظر بگیرید و در صورت تأیید، دامنهٔ مهار را به موارد درگیر محدود کنید.'],
  ['Do not close', 'تنها بر اساس این نتیجه پرونده را نبندید. رخدادهای داخلی و زمینهٔ مشاهدهٔ شاخص را بررسی کنید.'],
  ['Coverage is incomplete', 'پوشش کامل نیست. منابع بررسی‌نشده و خطاها را پیگیری کنید. نبود شواهد به معنی بی‌خطر بودن شاخص نیست.'],
];

const warnings = [
  ['External lookups disabled by the private', 'قانون شخصی شما استعلام خارجی را غیرفعال کرده است.'],
  ['External lookups disabled by network', 'طبق نوع شبکه یا سیاست سازمان، استعلام خارجی غیرفعال است.'],
  ['Internal/special-use', 'این نام برای استفادهٔ داخلی یا ویژه است و برای منابع خارجی فرستاده نشد.'],
  ['External context enrichment disabled', 'دریافت اطلاعات تکمیلی غیرفعال است. مالکیت شبکه و ارائه‌دهندهٔ ابر ممکن است نامشخص باشند.'],
  ['IP country/ISP', 'اطلاعات کشور و ارائه‌دهندهٔ اینترنت در دسترس نبود.'],
  ['WHOIS context', 'اطلاعات ثبت دامنه در دسترس نبود.'],
  ['Context collection failed', 'دریافت اطلاعات تکمیلی ناموفق بود. نتیجهٔ بررسی تهدید همچنان در دسترس است.'],
  ['ArvanCloud shared', 'این آدرس اشتراکی ابر آروان را مسدود نکنید. میزبان یا نشانی مشخص را بررسی کنید.'],
  ['Infrastructure information:', 'عضویت در یک زیرساخت خارجی به‌تنهایی برای مجاز شمردن این آدرس کافی نیست.'],
  ['Iranian domestic network:', 'شبکهٔ داخلی ایران است. به اثر تصمیم بر مشترکان و ارتباطات APN توجه کنید.'],
];

function translate(entries, message) {
  return entries.find(([prefix]) => message.startsWith(prefix))?.[1] ?? message;
}

export const advice = message => translate(guidance, message);
export function warning(message) {
  if (message.includes(': ranges unavailable')) return 'فهرست رنج‌های ' + message.split(':')[0] + ' در دسترس نبود. عضویت نامشخص است.';
  if (message.includes(': using stale last-known-good')) return 'آخرین فهرست معتبر ' + message.split(':')[0] + ' قدیمی است. مالکیت را بررسی کنید.';
  if (message.startsWith('Organization match FIRST: ')) return 'تطبیق با رنج سازمانی ' + message.slice('Organization match FIRST: '.length);
  return translate(warnings, message);
}
