import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <article className="legal-page">
      <header className="legal-page__head">
        <div className="eyebrow">مرام التحصيلي</div>
        <h1 className="legal-page__title">الصفحة غير موجودة</h1>
        <p className="legal-page__intro">الرابط غير صحيح، أو الصفحة نُقلت.</p>
      </header>
      <p>
        <Link to="/" className="btn">
          العودة للرئيسية
        </Link>
      </p>
    </article>
  );
}
