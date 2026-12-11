# -*- coding: utf-8 -*-
"""Generate Arabic RTL PDF for Maram Stripe / billing plan (discussion only)."""

from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path(__file__).with_name("MARAM-STRIPE-BILLING-PLAN.pdf")
FONT = r"C:\Windows\Fonts\tahoma.ttf"
FONT_B = r"C:\Windows\Fonts\tahomabd.ttf"

NAVY = HexColor("#0d467d")
LIGHT = HexColor("#eef4fb")
BORDER = HexColor("#c5d4e8")
MUTED = HexColor("#44566e")
BLACK = HexColor("#1a1a1a")

pdfmetrics.registerFont(TTFont("Arabic", FONT))
pdfmetrics.registerFont(TTFont("Arabic-Bold", FONT_B))


def ar(text: str) -> str:
    if not text:
        return ""
    return get_display(arabic_reshaper.reshape(text))


def P(text, style):
    return Paragraph(ar(text), style)


def build_styles():
    base = dict(fontName="Arabic", alignment=2, leading=16, textColor=BLACK)
    return {
        "cover": ParagraphStyle(
            "cover",
            fontName="Arabic-Bold",
            fontSize=22,
            leading=32,
            alignment=1,
            textColor=NAVY,
        ),
        "cover_sub": ParagraphStyle(
            "cover_sub",
            fontName="Arabic",
            fontSize=12,
            leading=18,
            alignment=1,
            textColor=MUTED,
        ),
        "h1": ParagraphStyle(
            "h1",
            fontName="Arabic-Bold",
            fontSize=15,
            leading=24,
            alignment=2,
            textColor=NAVY,
            spaceBefore=14,
            spaceAfter=8,
        ),
        "h2": ParagraphStyle(
            "h2",
            fontName="Arabic-Bold",
            fontSize=12,
            leading=20,
            alignment=2,
            textColor=NAVY,
            spaceBefore=10,
            spaceAfter=6,
        ),
        "body": ParagraphStyle("body", fontSize=10, spaceAfter=4, **base),
        "small": ParagraphStyle(
            "small",
            fontName="Arabic",
            fontSize=9,
            leading=14,
            alignment=2,
            textColor=MUTED,
            spaceAfter=3,
        ),
        "bullet": ParagraphStyle(
            "bullet",
            fontName="Arabic",
            fontSize=10,
            leading=15,
            alignment=2,
            textColor=BLACK,
            spaceAfter=3,
        ),
        "cell": ParagraphStyle(
            "cell",
            fontName="Arabic",
            fontSize=8.5,
            leading=13,
            alignment=2,
            textColor=BLACK,
        ),
        "cell_b": ParagraphStyle(
            "cell_b",
            fontName="Arabic-Bold",
            fontSize=8.5,
            leading=13,
            alignment=2,
            textColor=NAVY,
        ),
        "th": ParagraphStyle(
            "th",
            fontName="Arabic-Bold",
            fontSize=8.5,
            leading=13,
            alignment=1,
            textColor=white,
        ),
    }


def rtl_table(headers, rows, col_widths):
    styles = build_styles()
    # Visual RTL: reverse columns so first logical col appears on the right
    headers = list(reversed(headers))
    rows = [list(reversed(r)) for r in rows]
    col_widths = list(reversed(col_widths))

    data = [[P(h, styles["th"]) for h in headers]]
    for row in rows:
        data.append([P(c, styles["cell"]) for c in row])

    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), white),
                ("BACKGROUND", (0, 1), (-1, -1), white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return t


def bullets(items, styles):
    flow = []
    for item in items:
        flow.append(P("• " + item, styles["bullet"]))
    return flow


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Arabic", 8)
    canvas.setFillColor(MUTED)
    page = ar(f"صفحة {doc.page}")
    canvas.drawCentredString(A4[0] / 2, 1.2 * cm, page)
    canvas.setStrokeColor(BORDER)
    canvas.line(2 * cm, 1.7 * cm, A4[0] - 2 * cm, 1.7 * cm)
    canvas.restoreState()


def main():
    styles = build_styles()
    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        rightMargin=1.8 * cm,
        leftMargin=1.8 * cm,
        topMargin=1.6 * cm,
        bottomMargin=2.2 * cm,
        title="خطة ربط Stripe وتقسيط الاشتراكات — مرام التحصيلي",
        author="Maram Education",
    )
    story = []

    # Cover
    story.append(Spacer(1, 2.2 * cm))
    story.append(P("مرام التحصيلي", styles["cover"]))
    story.append(Spacer(1, 0.4 * cm))
    story.append(P("خطة ربط Stripe وتقسيط الاشتراكات", styles["cover"]))
    story.append(Spacer(1, 0.5 * cm))
    story.append(
        P(
            "وثيقة تصميم وتشغيل — للمراجعة قبل التنفيذ",
            styles["cover_sub"],
        )
    )
    story.append(
        P(
            "الإصدار: شبه أوتوماتيك · قسط٢ = ١ مارس · قسط٣ = ١ أبريل · لا استرجاع بعد انتهاء التجربة/للأقساط المدفوعة",
            styles["cover_sub"],
        )
    )
    story.append(Spacer(1, 0.8 * cm))
    story.append(
        P(
            "هذه الوثيقة تلخّص قرارات المنتج والمسارات القانونية/التشغيلية المتفق عليها. لا تُنفَّذ برمجيًا إلا بعد أمر تنفيذ صريح.",
            styles["body"],
        )
    )
    story.append(PageBreak())

    # 1
    story.append(P("١) الكيان وحساب Stripe", styles["h1"]))
    for x in [
        "الشركة مسجّلة في أمريكا مع سجل/بطاقة ضريبية أمريكية.",
        "حساب بنكي أمريكي مربوط بحساب Stripe.",
        "حساب Stripe جاهز (لوحة التحكم + مفاتيح API) — لا تُشارك المفاتيح داخل المستندات العامة.",
        "التسعير للطالب بالريال السعودي (SAR). التسوية للحساب الأمريكي قد تتم بالدولار مع تحويل Stripe؛ رسوم تحويل العملة مقبولة لدى الإدارة.",
        "مصر والسعودية ليستا دول تاجر مدعومة مباشرة على Stripe؛ الاعتماد هنا على الكيان الأمريكي المدعوم.",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    # 2
    story.append(P("٢) المنتج محل التركيز الآن", styles["h1"]))
    story.append(
        rtl_table(
            ["البند", "القرار"],
            [
                ["الباقة محل التنفيذ الآن", "الباقة الذهبية فقط"],
                ["السعر النهائي", "٩٩٠ ريال سعودي"],
                ["التقسيط", "٣ أقساط متساوية × ٣٣٠ ر.س"],
                ["شكل التحصيل", "٣ فواتير/عمليات منفصلة لكل طالب"],
                ["الباقة الفضية", "مؤجّلة — لن تُنفَّذ الآن"],
                ["العملة الظاهرة للطالب", "SAR"],
            ],
            [4.5 * cm, 12 * cm],
        )
    )

    # 3
    story.append(P("٣) تعريف المسار شبه الأوتوماتيك", styles["h1"]))
    story.append(
        P(
            "المسار الافتراضي لأي طالب بلا ملاحظات من الأدمن: النظام يجهّز فواتير/لينكات دفع في المواعيد المحددة، والطالب يدفع يدويًا من اللينك في كل قسط. لا يوجد خصم إجباري تلقائي من بطاقة محفوظة في هذه المرحلة.",
            styles["body"],
        )
    )
    story.append(P("ماذا يفعل الأدمن على Stripe Dashboard؟", styles["h2"]))
    for x in [
        "المسار العادي (لا ملاحظات): بعد بناء النظام — لا يحتاج الأدمن لإنشاء لينك لكل طالب وكل قسط من Dashboard.",
        "الاستثناءات فقط: يدخل Dashboard (أو لاحقًا شاشة أدمن مربوطة بـ Stripe) لعمل Invoice أو Payment Link.",
        "إلى أن يكتمل الربط البرمجي: يمكن مؤقتًا إنشاء فواتير المسار العادي يدويًا بنفس القواعد.",
        "الاسترجاع والنزاعات: من Dashboard مع الاحتفاظ بالأدلة.",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    # 4
    story.append(P("٤) رحلة الطالب — التجربة ثم الدفع", styles["h1"]))
    for i, x in enumerate(
        [
            "لينك «الحق الأسبوع المجاني / بداية الدورة» يحدده الأدمن.",
            "الطالب يسجّل حسابًا عاديًا وبياناته.",
            "زر/لينك يوجّهه إلى تيليجرام خدمة العملاء على الرقم 01505688548 (+201505688548).",
            "خدمة العملاء تتواصل؛ الأدمن يفعّل التجربة يدويًا لمدة ٧ أو ١٠ أيام بتاريخ يحدده.",
            "عند التفعيل يختار الأدمن إلزاميًا: «لا توجد ملاحظات» أو «توجد ملاحظات».",
            "رسالة داخل الموقع قبل/عند انتهاء التجربة بضرورة دفع المستحق حسب المسار.",
            "المسار العادي: بعد انتهاء التجربة → القسط الأول ٣٣٠، ثم ١ مارس → ٣٣٠، ثم ١ أبريل → ٣٣٠.",
        ],
        start=1,
    ):
        story.append(P(f"{i}. {x}", styles["bullet"]))

    story.append(PageBreak())

    # 5
    story.append(P("٥) مفتاح الأدمن (توجيه المسار)", styles["h1"]))
    story.append(
        rtl_table(
            ["اختيار الأدمن", "النتيجة"],
            [
                [
                    "لا توجد ملاحظات",
                    "شبه أوتوماتيك للكohort: بعد التجربة ثم ١ مارس ثم ١ أبريل",
                ],
                [
                    "توجد ملاحظات",
                    "قائمة الاستثناءات — بدون جدولة أقساط الكohort الافتراضية تلقائيًا إلا باختيار صريح",
                ],
            ],
            [4.5 * cm, 12 * cm],
        )
    )

    # 6 catalog
    story.append(P("٦) كتالوج الحالات وطريقة Stripe الأنسب لكل حالة", styles["h1"]))
    story.append(
        rtl_table(
            ["الرمز", "طلب الطالب", "أفضل طريقة Stripe", "ملاحظات تشغيل"],
            [
                [
                    "A",
                    "باقة كاملة — لا ملاحظات — مواعيد الكohort",
                    "٣ Invoices (أو لينكات مجدولة) × ٣٣٠",
                    "شبه أوتوماتيك؛ تفعيل ذهبي بعد نجاح القسط ١ + قفل الجدول؛ قسط٢=١ مارس · قسط٣=١ أبريل",
                ],
                [
                    "B",
                    "باقة كاملة — كاش مرة واحدة ٩٩٠",
                    "Invoice أو Payment Link واحد بمبلغ ٩٩٠",
                    "لا أقساط لاحقة؛ نفس قواعد فتح المحتوى حسب الجدول",
                ],
                [
                    "C",
                    "باقة كاملة — مواعيد أقساط مختلفة / متأخر",
                    "٣ Invoices بتواريخ يدخلها الأدمن",
                    "غالبًا ما زالت ٣×٣٣٠؛ الأدمن يحدد التواريخ بدل ١ مارس/١ أبريل",
                ],
                [
                    "D",
                    "حصة واحدة",
                    "Payment Link أو Invoice لمرة واحدة",
                    "وصف الحصة/المادة/التاريخ؛ تفعيل تلك الحصة فقط",
                ],
                [
                    "E",
                    "مادة واحدة",
                    "Invoice / Payment Link لمرة واحدة",
                    "وصف اسم المادة؛ تفعيل المادة فقط",
                ],
                [
                    "F",
                    "مادتين",
                    "Invoice / Payment Link لمرة واحدة",
                    "ذكر المادتين بالاسم في الوصف",
                ],
                [
                    "G",
                    "درس خصوصي فردي (مش مجموعة)",
                    "Invoice يدوي مفضّل",
                    "اسم الطالب + مادة + موعد/مدة + سعر؛ تفعيل المتفق عليه فقط",
                ],
            ],
            [1.4 * cm, 4.2 * cm, 5.2 * cm, 5.7 * cm],
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        P(
            "قاعدة اختيار: سعر ثابت متكرر → Payment Link من كتالوج. مبلغ/وصف مخصص أو خصوصي → Invoice.",
            styles["small"],
        )
    )

    # 7 decision tree
    story.append(P("٧) شجرة القرار", styles["h1"]))
    for x in [
        "تفعيل تجربة من الأدمن.",
        "├─ لا ملاحظات؟",
        "│    ├─ سداد كامل ٩٩٠؟ → مسار B",
        "│    └─ تقسيط عادي؟ → مسار A (٣٣٠ بعد التجربة + ١ مارس + ١ أبريل)",
        "└─ توجد ملاحظات؟",
        "     ├─ أقساط بتواريخ مختلفة → C",
        "     ├─ كاش كامل باتفاق → B",
        "     ├─ حصة واحدة → D",
        "     ├─ مادة واحدة → E",
        "     ├─ مادتين → F",
        "     └─ خصوصي فردي → G",
    ]:
        story.append(P(x, styles["small"]))

    story.append(PageBreak())

    # 8 Path A detail
    story.append(P("٨) تفاصيل المسار A — شبه الأوتوماتيك (خطوات دقيقة)", styles["h1"]))
    story.append(P("إعداد مرة واحدة لكل دورة/كohort", styles["h2"]))
    for x in [
        "تثبيت تواريخ الكohort: استحقاق القسط ٢ = ١ مارس، القسط ٣ = ١ أبريل (سنة الدورة).",
        "إعداد منتج/سعر في Stripe لبند «قسط باقة ذهبية ٣٣٠ SAR».",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    story.append(P("لكل طالب بعد تجربة + «لا ملاحظات»", styles["h2"]))
    for i, x in enumerate(
        [
            "إنشاء Customer في Stripe مربوط بحساب الطالب (إن لم يوجد).",
            "استحقاق القسط ١ = نهاية التجربة المجانية.",
            "عند الاستحقاق: إنشاء Invoice #1 بمبلغ ٣٣٠ SAR وإرسال لينك الدفع (إيميل Stripe و/أو رسالة داخل الموقع).",
            "الطالب يدفع من اللينك.",
            "عند invoice.paid (Webhook): تفعيل اشتراك ذهبي على المنصة + فتح المحتوى حسب جدول الحصص فقط.",
            "جدولة Invoice #2 (٣٣٠ — ١ مارس) و Invoice #3 (٣٣٠ — ١ أبريل).",
            "يوم الاستحقاق: تذكير Stripe + رسالة موقع «مستحق القسط».",
            "عند الدفع: تحديث حالة القسط. عند التأخير: لا محتوى جديد؛ ما فُتح يبقى؛ الحساب يبقى حتى يحذفه الأدمن.",
        ],
        start=1,
    ):
        story.append(P(f"{i}. {x}", styles["bullet"]))

    story.append(
        P(
            "دور الأدمن اليومي في هذا المسار: متابعة المتأخرين والدعم — وليس إنشاء لينك لكل قسط.",
            styles["body"],
        )
    )

    # 9 other paths short
    story.append(P("٩) ملخص سريع لباقي المسارات", styles["h1"]))
    story.append(P("B — كاش مرة واحدة", styles["h2"]))
    story.append(
        P(
            "اختيار الطالب أو الأدمن لـ«سداد كامل» → فاتورة/لينك ٩٩٠ → بعد الدفع اشتراك ذهبي كامل حسب قواعد الجدول → لا قسط ٢ أو ٣.",
            styles["body"],
        )
    )
    story.append(P("C — متأخر / تواريخ مختلفة", styles["h2"]))
    story.append(
        P(
            "الأدمن يختار «أقساط مخصصة» ويدخل تواريخ (ومبالغ إن لزم، والافتراضي ٣×٣٣٠). النظام أو Dashboard ينشئ ٣ فواتير. السلوك بعد أول دفع كالـ A.",
            styles["body"],
        )
    )
    story.append(P("D / E / F — حصة / مادة / مادتين", styles["h2"]))
    story.append(
        P(
            "من الملاحظات: اختيار النوع + السعر + الوصف الواضح → Payment Link أو Invoice لمرة واحدة → بعد الدفع تفعيل النطاق المتفق عليه فقط (ليس باقة ٩٩٠).",
            styles["body"],
        )
    )
    story.append(P("G — خصوصي فردي", styles["h2"]))
    story.append(
        P(
            "Invoice يدوي: اسم الطالب، مادة، موعد/مدة، سعر. التفعيل يدوي لما بيع فقط. لا دخول تلقائي لمجموعة الكohort إلا بتصريح الأدمن.",
            styles["body"],
        )
    )

    story.append(PageBreak())

    # 10 access + refund
    story.append(P("١٠) فتح المحتوى وقفل الملكية الفكرية", styles["h1"]))
    for x in [
        "بعد القسط الأول (أو السداد الكامل): يظهر/يشتغل محتوى الحصص التي بدأ معادها أو فات فقط.",
        "المحتوى القادم: يُرى مقفولًا — بدون دخول أو حل واجبات حتى يحين معاد الحصة.",
        "المحتوى السابق: يبقى مفتوحًا للمراجعة في أي وقت.",
        "هذا متوافق مع منطق قفل الجدول للباقة الذهبية؛ المطلوب لاحقًا ربطه بحالة الأقساط.",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    story.append(P("١١) التعثر في القسط ٢ أو ٣", styles["h1"]))
    for x in [
        "ما فُتح للطالب يبقى مفتوحًا طالما الحساب موجود.",
        "لا يُفتح أي جزء جديد حتى يدفع القسط المستحق أو يفتح الأدمن الحالة يدويًا.",
        "الحساب لا يُحذف تلقائيًا — الحذف قرار أدمن فقط.",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    story.append(P("١٢) سياسة الاسترجاع النقدي (محدَّثة)", styles["h1"]))
    for x in [
        "قاعدة الـ٤٠٪ ملغاة — لا تُستخدم.",
        "بعد انتهاء فترة التجربة المجانية (٧ أيام): لا يوجد استرجاع نقدي.",
        "أي قسط تم دفعه: لا يُسترجع.",
        "يُكتب ذلك بوضوح في الشروط وصفحة الدفع قبل إتمام أي قسط.",
        "أي استثناء إنساني نادر يبقى قرار إدارة يدوي خارج القاعدة الافتراضية (إن وُجد).",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    # 13 compliance
    story.append(P("١٣) متطلبات تقليل مشاكل Stripe (تشغيلية)", styles["h1"]))
    story.append(
        P(
            "ليست استشارة قانونية شاملة؛ هي قائمة تشغيل مستندة إلى متطلبات Stripe المنشورة للإفصاح والنزاعات.",
            styles["small"],
        )
    )
    for x in [
        "وصف نشاط صادق: تعليم/دورات — بدون وعود مضللة.",
        "قبل الدفع يظهر: السعر الكلي ٩٩٠، الأقساط ٣×٣٣٠، التواريخ (بعد التجربة، ١ مارس، ١ أبريل)، ونص المسار شبه الأوتوماتيك.",
        "سياسة استرجاع واضحة: لا استرجاع بعد انتهاء التجربة المجانية؛ والأقساط المدفوعة غير قابلة للاسترجاع.",
        "موافقة صريحة على الشروط قبل الدفع.",
        "بيان أن المحتوى يُفتح تدريجيًا حسب الجدول.",
        "بيان سلوك التعثر: بقاء القديموي السابق ووقف الجديد.",
        "العروض الفرعية (حصة/مادة/مادتين/خصوصي) بوصف نطاق وسعر واضحين.",
        "التنويه بإمكانية رسوم تحويل عملة على بطاقة الطالب.",
        "الاحتفاظ بأدلة الموافقة والفواتير وسجل الوصول للنزاعات.",
        "تصنيف نشاط تعليمي مناسب وبيانات الكيان مطابقة للحساب البنكي.",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    story.append(PageBreak())

    # 14 admin dashboard matrix
    story.append(P("١٤) متى يدخل الأدمن Stripe Dashboard؟", styles["h1"]))
    story.append(
        rtl_table(
            ["الحالة", "Dashboard؟", "الإجراء"],
            [
                [
                    "طالب عادي لا ملاحظات (بعد بناء النظام)",
                    "لا",
                    "متابعة فقط عند الحاجة",
                ],
                [
                    "قبل اكتمال الربط البرمجي",
                    "نعم مؤقتًا",
                    "إنشاء فواتير بنفس قواعد المسار A",
                ],
                [
                    "كاش / حصة / مادة / مادتين / خصوصي / تواريخ شاذة",
                    "نعم",
                    "Invoice أو Payment Link بالمبلغ والوصف",
                ],
                ["استرجاع نقدي", "نعم", "Refund على الدفعة المعنية"],
                ["نزاع أو إثبات دفع", "نعم", "تحميل الفاتورة والأدلة"],
            ],
            [6.2 * cm, 3.3 * cm, 7 * cm],
        )
    )

    # 15 implementation
    story.append(P("١٥) مراحل التنفيذ المقترحة (بعد أمر التنفيذ)", styles["h1"]))
    for i, x in enumerate(
        [
            "تحديث سياسات الموقع: شروط + لا استرجاع بعد التجربة / للأقساط المدفوعة + نص التقسيط شبه الأوتوماتيك + العروض الفرعية.",
            "Stripe Catalog: منتجات/أسعار (قسط ٣٣٠، باقة ٩٩٠، وقوالب لاحقة للحصة/المادة).",
            "لوحة أدمن: تفعيل تجربة + لا ملاحظات/ملاحظات + نوع الاستثناء.",
            "مسار A: Customer + ٣ فواتير بمواعيد (بعد التجربة، ١ مارس، ١ أبريل) + رسائل الموقع + Webhooks.",
            "مسار B و C: سداد كامل + أقساط مخصصة.",
            "مسارات D–G: مانوال من Dashboard أولًا؛ لاحقًا أزرار أدمن اختيارية.",
            "قفل المحتوى الجديد عند تعثر الأقساط.",
            "اختبار Test mode كامل قبل Live.",
        ],
        start=1,
    ):
        story.append(P(f"{i}. {x}", styles["bullet"]))

    # 16 open
    story.append(P("١٦) نقاط معلّقة قبل/أثناء التنفيذ", styles["h1"]))
    for x in [
        "تواريخ الكohort مثبتة: ١ مارس ٢٠٢٦ و١ أبريل ٢٠٢٦.",
        "أسعار حصة واحدة / مادة واحدة / مادتين / خصوصي — أو الإبقاء على مبلغ يدخله الأدمن يدويًا.",
        "تيليجرام خدمة العملاء: 01505688548 (مصر، يُعرض كـ +201505688548 في اللينك).",
        "مفاتيح Stripe Test ثم Live في بيئة السيرفر (بدون وضعها في Git).",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    story.append(Spacer(1, 0.6 * cm))
    story.append(P("١٧) خلاصة القرار المعتمد", styles["h1"]))
    for x in [
        "نظام التحصيل الأساسي: شبه أوتوماتيك (فواتير/لينكات في المواعيد — الطالب يدفع).",
        "الافتراضي بلا ملاحظات أدمن: بعد التجربة ثم ١ مارس ثم ١ أبريل بمبلغ ٣٣٠ لكل قسط.",
        "لا استرجاع بعد انتهاء التجربة المجانية؛ والقسط المدفوع غير قابل للاسترجاع.",
        "الاستثناءات والعروض الجزئية والخصوصي والكاش والتواريخ الشاذة: مانوال عبر Invoice/Payment Link.",
        "لا باقة فضية في هذه المرحلة.",
    ]:
        story.append(P("• " + x, styles["bullet"]))

    story.append(Spacer(1, 1 * cm))
    story.append(
        P(
            "— نهاية الوثيقة —",
            styles["cover_sub"],
        )
    )

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(OUT)


if __name__ == "__main__":
    main()
