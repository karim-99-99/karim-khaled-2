import { Link } from "react-router-dom";
import LegalPage, { ContactBlock, LegalSection } from "../../components/LegalPage";
import { BUSINESS, telegramHref } from "../../legal/business";

export default function RefundPolicy() {
  const trial = BUSINESS.freeTrialDaysDefault;
  const tg = telegramHref("برجاء تفعيل الاشتراك المجاني");
  return (
    <LegalPage
      title="سياسة الاسترداد والإلغاء"
      titleEn="Refund & cancellation policy"
      intro="نوضح هنا متى يحق لك استرداد المبلغ، وكيف تطلب ذلك، وما الذي يحدث عند الإلغاء أو التأخر عن قسط."
      englishSummary={
        <>
          <ul>
            <li>
              Gold plan: <strong>{BUSINESS.goldPriceSar} SAR</strong>, optionally in{" "}
              <strong>{BUSINESS.goldInstallmentCount} invoices</strong> of{" "}
              <strong>{BUSINESS.goldInstallmentSar} SAR</strong> (after the free trial,
              then {BUSINESS.goldInstallment2Due}, then {BUSINESS.goldInstallment3Due}).
              Payments are collected via {BUSINESS.paymentProcessor} invoice/payment
              links (student pays each due invoice). Plans do not auto-renew.
            </li>
            <li>
              Students may receive a <strong>free trial of {trial} days</strong> (or{" "}
              {BUSINESS.freeTrialDaysAlt} days when set by admin) before the first paid
              installment.
            </li>
            <li>
              <strong>No cash refund after the free trial ends.</strong> Any installment
              that has been paid is <strong>non-refundable</strong>.
            </li>
            <li>
              Full refund remains available for duplicate charges, unauthorised card
              use (after verification), or a technical fault on our side that we cannot
              fix within 3 business days.
            </li>
            <li>
              If a later installment is late or unpaid: previously unlocked content stays
              available; no new content unlocks until the installment is paid or an admin
              re-opens access. The account remains until an admin deletes it.
            </li>
            <li>
              Contact support on Telegram{" "}
              <span dir="ltr">{BUSINESS.supportTelegram}</span> or email{" "}
              {BUSINESS.supportEmail} before opening a bank dispute.
            </li>
          </ul>
        </>
      }
    >
      <LegalSection title="١. طبيعة الاشتراك والتقسيط">
        <p>
          الباقة الذهبية المعروضة حالياً بسعر{" "}
          <strong>{BUSINESS.goldPriceSar} ريالاً سعودياً</strong>. يمكن سدادها كاملة مرة
          واحدة، أو على{" "}
          <strong>
            {BUSINESS.goldInstallmentCount} أقساط متساوية × {BUSINESS.goldInstallmentSar}{" "}
            ر.س
          </strong>{" "}
          عبر فواتير/روابط دفع منفصلة من خلال {BUSINESS.paymentProcessor} (يدفع الطالب كل
          قسط مستحق من الرابط — بدون خصم تلقائي إجباري من البطاقة في المسار شبه
          الأوتوماتيك).
        </p>
        <ul>
          <li>
            القسط الأول: بعد انتهاء الفترة التجريبية المجانية التي يفعّلها المدير.
          </li>
          <li>
            القسط الثاني:{" "}
            <strong>{BUSINESS.goldInstallment2LabelAr}</strong>.
          </li>
          <li>
            القسط الثالث:{" "}
            <strong>{BUSINESS.goldInstallment3LabelAr}</strong>.
          </li>
        </ul>
        <p>
          الاستثناءات (مواعيد مختلفة، حصة واحدة، مادة، خصوصي، أو سداد كامل باتفاق خاص)
          تتم يدوياً عبر فاتورة أو رابط دفع يعدّه المدير. الاشتراك لا يتجدد تلقائياً.
        </p>
      </LegalSection>

      <LegalSection title="٢. الفترة التجريبية المجانية">
        <p>
          يحق للمدير تفعيل تجربة مجانية لمدة{" "}
          <strong>{trial} أيام</strong> (أو {BUSINESS.freeTrialDaysAlt} أيام حسب قرار
          الإدارة). بعد التسجيل يوجَّه الطالب إلى تيليجرام خدمة العملاء لطلب التفعيل:{" "}
          <a href={tg} target="_blank" rel="noreferrer" dir="ltr">
            {BUSINESS.supportTelegram}
          </a>
          .
        </p>
      </LegalSection>

      <LegalSection title="٣. سياسة الاسترداد النقدي">
        <ul>
          <li>
            <strong>بعد انتهاء الفترة التجريبية المجانية: لا يوجد استرداد نقدي.</strong>
          </li>
          <li>
            <strong>أي قسط تم دفعه غير قابل للاسترداد.</strong>
          </li>
          <li>
            يبقى الاسترداد الكامل متاحاً فقط في الحالات التالية بعد التحقق:
            <ul>
              <li>خصم مكرر لنفس الطلب بالخطأ.</li>
              <li>عملية دفع دون تفويض صاحب البطاقة.</li>
              <li>
                عطل تقني من جهتنا يمنع الوصول ولم يُصلح خلال ٣ أيام عمل من إبلاغنا.
              </li>
            </ul>
          </li>
          <li>يبقى حقك محفوظاً في أي حالة يوجبها القانون المعمول به.</li>
        </ul>
      </LegalSection>

      <LegalSection title="٤. التأخر عن قسط أو عدم إكمال الأقساط">
        <ul>
          <li>
            المحتوى الذي فُتح لك سابقاً (حسب جدول الحصص) يبقى متاحاً للمراجعة طالما
            الحساب موجود.
          </li>
          <li>
            لا يُفتح محتوى جديد إلى أن تسدّد القسط المستحق أو يفتح المدير الوصول يدوياً.
          </li>
          <li>لا يُحذف الحساب تلقائياً؛ الحذف يتم بقرار من الإدارة فقط.</li>
        </ul>
      </LegalSection>

      <LegalSection title="٥. فتح المحتوى (الملكية الفكرية)">
        <p>
          بعد سداد القسط الأول (أو السداد الكامل)، يُفتح للطالب محتوى الحصص التي حان أو
          فات موعدها في جدول مجموعته فقط. الدروس القادمة تظهر مقفلة دون دخول أو حل
          واجبات حتى يحين موعد الحصة. ما سبق يبقى مفتوحاً للمراجعة.
        </p>
      </LegalSection>

      <LegalSection title="٦. كيف تتواصل لطلب استرداد (الحالات الاستثنائية فقط)">
        <ol>
          <li>
            راسلنا على{" "}
            <a href={`mailto:${BUSINESS.supportEmail}`} dir="ltr">
              {BUSINESS.supportEmail}
            </a>{" "}
            أو تيليجرام{" "}
            <a href={tg} target="_blank" rel="noreferrer" dir="ltr">
              {BUSINESS.supportTelegram}
            </a>{" "}
            أو واتساب <span dir="ltr">{BUSINESS.supportWhatsapp}</span>.
          </li>
          <li>اذكر البريد المسجّل، وتاريخ الدفع، ورقم/مرجع الفاتورة إن وُجد، وسبب الطلب.</li>
          <li>نرد عليك {BUSINESS.responseTime}.</li>
          <li>
            إن وُافق على استرداد استثنائي يُعاد المبلغ إلى{" "}
            <strong>نفس وسيلة الدفع</strong> خلال {BUSINESS.refundProcessingDays}.
          </li>
        </ol>
      </LegalSection>

      <LegalSection title="٧. الإلغاء">
        <p>
          لأن الاشتراك لا يتجدد تلقائياً، لن يُخصم مبلغ جديد دون اختيارك. إيقاف الأقساط
          اللاحقة يعني وقف فتح المحتوى الجديد وفق البند ٤، دون استرداد للأقساط المدفوعة.
        </p>
      </LegalSection>

      <LegalSection title="٨. الاعتراض على عملية دفع">
        <p>
          إذا رأيت خصماً لا تعرفه باسم{" "}
          <span dir="ltr">{BUSINESS.statementDescriptor}</span>، تواصل معنا أولاً قبل فتح
          نزاع لدى البنك. نتعاون مع البنوك ومزوّد الدفع {BUSINESS.paymentProcessor}.
        </p>
      </LegalSection>

      <LegalSection title="٩. تواصل معنا">
        <ContactBlock />
        <p style={{ marginTop: 12 }}>
          راجع أيضاً <Link to="/terms"><strong>الشروط والأحكام</strong></Link> و{" "}
          <Link to="/pricing"><strong>الأسعار والباقات</strong></Link>.
        </p>
      </LegalSection>
    </LegalPage>
  );
}
