import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { telegramHref } from "../../legal/business";
import { fetchPlans } from "../../utils/plans";
import "../../styles/pricing-exact.css";

export default function Pricing() {
  const ctaTo = "/activate";
  const [gold, setGold] = useState(null);
  useEffect(() => {
    fetchPlans()
      .then((data) => setGold((data.plans || []).find((p) => p.id === "gold") || null))
      .catch(() => setGold(null));
  }, []);
  const wa = telegramHref("مرحبا، أحتاج باقة مخصصة مع مرام");

  return (
    <div className="pricing-exact">
      <div className="head">
        <small>مرام التحصيلي</small>
        <h1>الأسعار والباقات</h1>
        <div className="note">
          <span>✓ دفع آمن</span>
          <span>✓ لا تتجدد تلقائياً</span>
          <span>✓ تُفعّل فور الدفع</span>
        </div>
      </div>

      <div className="cards">
        <div className="card silver">
          <h2>الباقة الفضية</h2>
          <div className="sub">للمذاكرة الذاتية بالمحتوى المسجّل</div>
          <div className="price">
            <strong>190</strong>
            <span>ريال</span>
          </div>
          <div className="per">📅 صالحة حتى نهاية اختبار التحصيلي — الفترة الثانية</div>
          <ul>
            <li><span className="ck">✓</span>كل الدروس المرئية في المواد الأربع</li>
            <li><span className="ck">✓</span>تجميعات الأسئلة مع الحلول والشرح</li>
            <li><span className="ck">✓</span>اختبارات المحاكاة وتقارير النتائج</li>
            <li><span className="ck">✓</span>متابعة مستواك أولاً بأول</li>
          </ul>
          <span className="btn" style={{ cursor: "not-allowed", opacity: 0.7 }}>قريباً</span>
        </div>

        <div className="card gold">
          <span className="pop">⭐ الأكثر طلباً</span>
          <h2>الباقة الذهبية</h2>
          <div className="sub">حصص مباشرة ومتابعة كاملة مع المدرسين</div>
          <div className="offer">
            <span className="ob">🔥 عرض التسجيل المبكر</span>
            <span className="save">وفّر 510 ريال</span>
          </div>
          <div className="price">
            <strong>{gold?.full_price || gold?.price || "—"}</strong>
            <span>ريال</span>
            <s>1500 ريال</s>
          </div>
          <div className="inst">
            💳 أو قسّطها على <b>{gold?.installment_count || "—"} دفعات</b> × <b>{gold?.installment_amount || "—"} ريال</b>
            <div>خصم {gold?.discount_percent || 5}% عند الدفع مرة واحدة</div>
          </div>
          <div className="per" style={{ marginTop: 10 }}>
            📅 صالحة حتى نهاية اختبار التحصيلي — الفترة الثانية
          </div>
          <div className="spec">
            <div>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <rect x="3" y="4" width="18" height="18" rx="2" />
                <path d="M16 2v4M8 2v4M3 10h18" />
              </svg>
              <strong>14 أسبوع</strong>
              <span>مدة الدورة</span>
            </div>
            <div>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M3 12h4l3 8 4-16 3 8h4" />
              </svg>
              <strong>5 أيام</strong>
              <span>في الأسبوع</span>
            </div>
            <div>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 2" />
              </svg>
              <strong>ساعتان</strong>
              <span>مدة الحصة يومياً</span>
            </div>
          </div>
          <ul>
            <li><span className="ck">✓</span>الحصص المباشرة مع المدرس في مجموعة صغيرة</li>
            <li><span className="ck">✓</span>تسجيلات الحصص المباشرة في المواد الأربع</li>
            <li><span className="ck">✓</span>بنك تجميعات مع الحلول والشرح</li>
            <li className="hl"><span className="ck">✓</span>مجموعة واتساب وتواصل مباشر مع المدرسين</li>
            <li><span className="ck">✓</span>متابعة المدرس للنتائج والواجبات</li>
            <li><span className="ck">✓</span>اختبارات يضعها المدرس للمجموعة</li>
          </ul>
          <Link className="btn" to={ctaTo}>اشترك الآن ←</Link>
        </div>
      </div>

      <div className="custom">
        <div className="cl">
          <span className="ci">🧩</span>
          <div>
            <small>باقة مخصصة</small>
            <h3>تحتاج شي مختلف؟ نصمم لك باقتك الخاصة</h3>
            <div className="opts">
              <span>📘 مادة واحدة فقط</span>
              <span>👤 حصص فردية لمادة كاملة</span>
              <span>🎯 حصص فردية لمواضيع معينة</span>
            </div>
          </div>
        </div>
        <a className="cbtn" href={wa} target="_blank" rel="noreferrer">
          <svg viewBox="0 0 24 24" fill="currentColor" style={{ width: 22, height: 22 }} aria-hidden="true">
            <path d="M11.94 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0zm4.96 7.22c.1 0 .47.03.66.14a.5.5 0 0 1 .17.33c.02.09.01.31-.02.47-.18 1.9-.96 6.5-1.36 8.63-.17.9-.5 1.2-.82 1.23-.7.06-1.22-.46-1.9-.9-1.06-.7-1.65-1.13-2.68-1.8-1.18-.78-.42-1.21.26-1.91.18-.18 3.25-2.98 3.3-3.23.01-.03.01-.15-.06-.21s-.17-.04-.25-.02c-.1.02-1.79 1.14-5.06 3.35-.48.33-.91.49-1.3.48-.43-.01-1.25-.24-1.87-.44-.75-.24-1.35-.37-1.3-.79.03-.22.32-.44.89-.67 3.5-1.52 5.83-2.53 7-3.01 3.33-1.39 4.03-1.63 4.48-1.64z" />
          </svg>
          تواصل معنا
        </a>
      </div>
    </div>
  );
}
