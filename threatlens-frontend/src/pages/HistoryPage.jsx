import ScanList from '../components/ScanList';

export default function HistoryPage() {
  return <div className="page">
    <h1>تاریخچهٔ جست‌وجو</h1>
    <p className="muted">با انتخاب هر ردیف، گزارش ذخیره‌شده در زمان همان بررسی را می‌بینید.</p>
    <ScanList />
  </div>;
}
