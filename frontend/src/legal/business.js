/**
 * Business facts shown on the public pages Stripe reviews
 * (About, Pricing, Terms, Privacy, Refund policy, Contact, footer).
 *
 * Keep legalName and statementDescriptor identical to the Stripe account.
 */
export const BUSINESS = {
  brand: "مرام التحصيلي",
  brandLatin: "Maram Edu",
  tagline: "للتحصيلي بإتقان",
  // Registered legal name as it appears on Stripe
  legalName: "Maram Education",
  // Appears on the student's card statement (must match Stripe)
  statementDescriptor: "Maram Edu",
  website: "https://maramedu.com",
  supportEmail: "Maramedu@icloud.com",
  supportEmailAlt: "Keemkh59@icloud.com",
  supportPhone: "",
  supportWhatsapp: "",
  supportTelegram: "@MARAMEDU0",
  supportHours: "يومياً من ١٠ صباحاً حتى ١٠ مساءً (بتوقيت السعودية)",
  supportHoursEn: "daily, 10:00–22:00 Saudi time (Asia/Riyadh)",
  responseTime: "خلال يوم عمل واحد",
  // Public-facing copy for Saudi students (medium #36).
  address: "خدمة تعليمية لطلاب التحصيلي في المملكة العربية السعودية",
  country: "السعودية",
  governingLaw: "الأنظمة المعمول بها في المملكة العربية السعودية",
  // Free trial (admin may set 7 or 10 days). After it ends: no cash refund.
  freeTrialDaysDefault: 7,
  freeTrialDaysAlt: 10,
  // Paid installments / amounts paid after trial are non-refundable.
  paidAmountsRefundable: false,
  refundProcessingDays: "٥ إلى ١٠ أيام عمل",
  refundProcessingDaysEn: "5–10 business days",
  // Gold cohort billing (semi-automatic invoices).
  goldPriceSar: 990,
  goldInstallmentSar: 330,
  goldInstallmentCount: 3,
  goldInstallment2Due: "2027-03-01",
  goldInstallment3Due: "2027-04-01",
  goldInstallment2LabelAr: "١ مارس ٢٠٢٧",
  goldInstallment3LabelAr: "١ أبريل ٢٠٢٧",
  minAge: 13,
  acceptedCards: ["Visa", "Mastercard", "mada", "Apple Pay"],
  paymentProcessor: "Stripe",
  lastUpdated: "٣ ديسمبر ٢٠٢٦",
  social: {
    // Public support is Telegram only — no phone/WhatsApp number shown to students or guests.
    whatsapp: "",
    instagram: "https://www.instagram.com/maramedu0",
    tiktok: "https://www.tiktok.com/@maramedu0",
    telegram: "https://t.me/MARAMEDU0",
    x: "https://x.com/maramedu0",
  },
};

export function whatsappHref(text = "") {
  const base = BUSINESS.social.whatsapp || BUSINESS.social.telegram;
  if (!text) return base;
  return `${base}?text=${encodeURIComponent(text)}`;
}

/** Opens Telegram support chat (@MARAMEDU0). Optional prefilled text. */
export function telegramHref(text = "") {
  const base = BUSINESS.social.telegram;
  if (!text) return base;
  return `${base}?text=${encodeURIComponent(text)}`;
}

export const LEGAL_LINKS = [
  { to: "/about", label: "من نحن" },
  { to: "/pricing", label: "الأسعار والباقات" },
  { to: "/terms", label: "الشروط والأحكام" },
  { to: "/privacy", label: "سياسة الخصوصية" },
  { to: "/refund-policy", label: "سياسة الاسترداد والإلغاء" },
  { to: "/contact", label: "اتصل بنا" },
];
