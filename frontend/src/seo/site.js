/** Public search settings. Canonical host is www because the apex 308-redirects there. */

export const SITE_ORIGIN = "https://www.maramedu.com";
export const SITE_NAME = "مرام التحصيلي";
export const OG_IMAGE = `${SITE_ORIGIN}/banner.png`;
export const OG_IMAGE_ALT = "مرام التحصيلي — دروس وحصص مباشرة لاختبار التحصيلي";
export const THEME_COLOR = "#0d467d";
export const SITEMAP_LASTMOD = "2026-11-30";

const ORG = {
  legalName: "Maram Education",
  email: "Maramedu@icloud.com",
  telephone: "+201505688548",
};

export const FAQS = [
  {
    open: true,
    q: "هل الحصص مباشرة أو مسجلة؟",
    a: "الحصص مباشرة وتفاعلية مع المعلم، وكل حصة تُسجَّل ويمكنك الرجوع إليها في أي وقت.",
  },
  { q: "كم عدد الطلاب في المجموعة؟", a: "المجموعات صغيرة ولا يتجاوز عددها 10 طلاب." },
  { q: "هل أقدر أجرّب قبل الاشتراك؟", a: "نعم، أول أسبوع مجاناً قبل ما تدفع." },
  { q: "هل الاشتراك يتجدد تلقائياً؟", a: "لا، الاشتراك مدفوع مقدماً ولا يتجدد تلقائياً." },
];

export const PUBLIC_PAGES = [
  {
    path: "/",
    crumb: "الرئيسية",
    changefreq: "weekly",
    priority: "1.0",
    title: "مرام التحصيلي — دروس وتجميعات وحصص مباشرة لاختبار التحصيلي",
    description:
      "منصة مرام التحصيلي: دروس تأسيس مرئية، تجميعات أسئلة مع الحلول، اختبارات محاكاة، وحصص مباشرة. اشتراكات مدفوعة مقدّماً لا تتجدد تلقائياً.",
  },
  {
    path: "/about",
    crumb: "من نحن",
    changefreq: "monthly",
    priority: "0.8",
    title: "من نحن | مرام التحصيلي",
    description:
      "مرام التحصيلي منصة لطلاب اختبار التحصيلي: شرح مرئي، بنك أسئلة، وحصص مباشرة في الرياضيات والفيزياء والكيمياء والأحياء.",
  },
  {
    path: "/pricing",
    crumb: "الأسعار",
    changefreq: "weekly",
    priority: "0.9",
    title: "الأسعار والباقات | مرام التحصيلي",
    description:
      "أسعار باقات مرام التحصيلي. اشتراك مدفوع مقدماً يُفعّل فور الدفع ولا يتجدد تلقائياً، مع دروس وتجميعات واختبارات.",
  },
  {
    path: "/contact",
    crumb: "اتصل بنا",
    changefreq: "monthly",
    priority: "0.7",
    title: "اتصل بنا | مرام التحصيلي",
    description: "تواصل مع دعم مرام التحصيلي عبر البريد والواتساب. نرد خلال يوم عمل واحد.",
  },
  {
    path: "/register",
    crumb: "إنشاء حساب",
    changefreq: "monthly",
    priority: "0.6",
    title: "إنشاء حساب | مرام التحصيلي",
    description: "أنشئ حسابك في مرام التحصيلي واحجز مقعدك في دروس التحصيلي والتجميعات والحصص المباشرة.",
  },
  {
    path: "/login",
    crumb: "تسجيل الدخول",
    changefreq: "monthly",
    priority: "0.4",
    title: "تسجيل الدخول | مرام التحصيلي",
    description: "تسجيل الدخول إلى منصة مرام التحصيلي لمتابعة الدروس والتجميعات والحصص المباشرة.",
  },
  {
    path: "/terms",
    crumb: "الشروط والأحكام",
    changefreq: "yearly",
    priority: "0.3",
    title: "الشروط والأحكام | مرام التحصيلي",
    description: "الشروط والأحكام لاستخدام منصة مرام التحصيلي وشراء الاشتراكات المدفوعة مقدماً.",
  },
  {
    path: "/privacy",
    crumb: "سياسة الخصوصية",
    changefreq: "yearly",
    priority: "0.3",
    title: "سياسة الخصوصية | مرام التحصيلي",
    description: "سياسة الخصوصية في مرام التحصيلي: البيانات التي نجمعها، لماذا نستخدمها، وكيف تتحكم فيها.",
  },
  {
    path: "/refund-policy",
    crumb: "سياسة الاسترداد",
    changefreq: "yearly",
    priority: "0.3",
    title: "سياسة الاسترداد والإلغاء | مرام التحصيلي",
    description: "سياسة الاسترداد في مرام التحصيلي: لا استرداد بعد انتهاء التجربة المجانية، والأقساط المدفوعة غير قابلة للاسترجاع.",
  },
];

export const PRIVATE_PREFIXES = [
  "/admin",
  "/teacher",
  "/courses",
  "/lessons",
  "/sections",
  "/tests",
  "/exam",
  "/results",
  "/profile",
  "/schedule",
  "/daily-tasks",
  "/subscription",
  "/auth",
  "/smart-plan",
];

const NOT_FOUND = {
  title: "الصفحة غير موجودة | مرام التحصيلي",
  description: "الصفحة المطلوبة غير متوفرة على منصة مرام التحصيلي.",
};

const PRIVATE_PAGE = {
  title: "صفحة خاصة | مرام التحصيلي",
  description: "هذه الصفحة خاصة بالحساب ولا تظهر في نتائج البحث.",
};

export function normalizePath(pathname) {
  if (!pathname) return "/";
  let path = String(pathname).split("?")[0].split("#")[0];
  if (path.length > 1 && path.endsWith("/")) path = path.slice(0, -1);
  return path || "/";
}

export function isPrivatePath(pathname) {
  const path = normalizePath(pathname);
  return PRIVATE_PREFIXES.some((prefix) => path === prefix || path.startsWith(`${prefix}/`));
}

export function pageUrl(path) {
  return path === "/" ? `${SITE_ORIGIN}/` : `${SITE_ORIGIN}${path}`;
}

export function resolveSeo(pathname) {
  const path = normalizePath(pathname);
  const pub = PUBLIC_PAGES.find((page) => page.path === path);
  if (pub) {
    return {
      ...pub,
      url: pageUrl(path),
      robots: "index, follow, max-image-preview:large",
      indexable: true,
    };
  }
  const hidden = isPrivatePath(path);
  const base = hidden ? PRIVATE_PAGE : NOT_FOUND;
  return {
    ...base,
    path,
    url: pageUrl(path),
    robots: hidden ? "noindex, nofollow" : "noindex, follow",
    indexable: false,
  };
}

export function jsonLdFor(seo) {
  const orgId = `${SITE_ORIGIN}/#organization`;
  const websiteId = `${SITE_ORIGIN}/#website`;
  const graph = [
    {
      "@type": "EducationalOrganization",
      "@id": orgId,
      name: SITE_NAME,
      legalName: ORG.legalName,
      url: `${SITE_ORIGIN}/`,
      logo: `${SITE_ORIGIN}/maram-real.png`,
      image: OG_IMAGE,
      email: ORG.email,
      telephone: ORG.telephone,
      address: { "@type": "PostalAddress", addressCountry: "EG" },
      areaServed: "SA",
    },
    {
      "@type": "WebSite",
      "@id": websiteId,
      url: `${SITE_ORIGIN}/`,
      name: SITE_NAME,
      inLanguage: "ar",
      publisher: { "@id": orgId },
    },
  ];

  const webPage = {
    "@type": "WebPage",
    "@id": `${seo.url}#webpage`,
    url: seo.url,
    name: seo.title,
    description: seo.description,
    isPartOf: { "@id": websiteId },
    inLanguage: "ar",
  };

  if (seo.indexable && seo.path !== "/") {
    webPage.breadcrumb = {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "الرئيسية", item: `${SITE_ORIGIN}/` },
        { "@type": "ListItem", position: 2, name: seo.crumb || seo.title, item: seo.url },
      ],
    };
  }

  graph.push(webPage);

  if (seo.path === "/") {
    graph.push({
      "@type": "FAQPage",
      "@id": `${SITE_ORIGIN}/#faq`,
      mainEntity: FAQS.map((faq) => ({
        "@type": "Question",
        name: faq.q,
        acceptedAnswer: { "@type": "Answer", text: faq.a },
      })),
    });
  }

  return { "@context": "https://schema.org", "@graph": graph };
}

function escAttr(value) {
  return String(value).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}

function escHtml(value) {
  return String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

export function renderStaticHead() {
  const seo = resolveSeo("/");
  const ld = JSON.stringify(jsonLdFor(seo)).replace(/</g, "\\u003c");
  const tags = [
    `<title>${escHtml(seo.title)}</title>`,
    `<meta name="description" content="${escAttr(seo.description)}" />`,
    `<meta name="robots" content="${seo.robots}" />`,
    `<meta name="theme-color" content="${THEME_COLOR}" />`,
    `<meta name="application-name" content="${escAttr(SITE_NAME)}" />`,
    `<link rel="canonical" href="${seo.url}" />`,
    `<link rel="alternate" hreflang="ar" href="${seo.url}" />`,
    `<link rel="alternate" hreflang="x-default" href="${seo.url}" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:site_name" content="${escAttr(SITE_NAME)}" />`,
    `<meta property="og:locale" content="ar_SA" />`,
    `<meta property="og:title" content="${escAttr(seo.title)}" />`,
    `<meta property="og:description" content="${escAttr(seo.description)}" />`,
    `<meta property="og:url" content="${seo.url}" />`,
    `<meta property="og:image" content="${OG_IMAGE}" />`,
    `<meta property="og:image:alt" content="${escAttr(OG_IMAGE_ALT)}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:title" content="${escAttr(seo.title)}" />`,
    `<meta name="twitter:description" content="${escAttr(seo.description)}" />`,
    `<meta name="twitter:image" content="${OG_IMAGE}" />`,
    `<script type="application/ld+json" id="seo-jsonld">${ld}</script>`,
  ];
  return tags.join("\n    ");
}

export function renderBootScript() {
  const payload = {
    origin: SITE_ORIGIN,
    siteName: SITE_NAME,
    image: OG_IMAGE,
    imageAlt: OG_IMAGE_ALT,
    theme: THEME_COLOR,
    pages: PUBLIC_PAGES.map(({ path, title, description, crumb }) => ({
      path,
      title,
      description,
      crumb,
    })),
    privatePrefixes: PRIVATE_PREFIXES,
    notFound: NOT_FOUND,
    privatePage: PRIVATE_PAGE,
    faqs: FAQS.map(({ q, a }) => ({ q, a })),
    org: ORG,
  };
  const json = JSON.stringify(payload).replace(/</g, "\\u003c");
  return `(() => {
    const data = ${json};
    let path = location.pathname.split("?")[0].split("#")[0];
    if (path.length > 1 && path.endsWith("/")) path = path.slice(0, -1);
    path = path || "/";
    const pub = data.pages.find((page) => page.path === path);
    const hidden = data.privatePrefixes.some((prefix) => path === prefix || path.startsWith(prefix + "/"));
    const page = pub || (hidden ? data.privatePage : data.notFound);
    const robots = pub ? "index, follow, max-image-preview:large" : (hidden ? "noindex, nofollow" : "noindex, follow");
    const url = data.origin + (path === "/" ? "/" : path);
    document.title = page.title;
    const setMeta = (attr, key, content) => {
      let el = document.head.querySelector("meta[" + attr + "=\\"" + key + "\\"]");
      if (!el) {
        el = document.createElement("meta");
        el.setAttribute(attr, key);
        document.head.appendChild(el);
      }
      el.setAttribute("content", content);
    };
    setMeta("name", "description", page.description);
    setMeta("name", "robots", robots);
    setMeta("name", "theme-color", data.theme);
    setMeta("name", "application-name", data.siteName);
    setMeta("property", "og:type", "website");
    setMeta("property", "og:site_name", data.siteName);
    setMeta("property", "og:locale", "ar_SA");
    setMeta("property", "og:title", page.title);
    setMeta("property", "og:description", page.description);
    setMeta("property", "og:url", url);
    setMeta("property", "og:image", data.image);
    setMeta("property", "og:image:alt", data.imageAlt);
    setMeta("name", "twitter:card", "summary_large_image");
    setMeta("name", "twitter:title", page.title);
    setMeta("name", "twitter:description", page.description);
    setMeta("name", "twitter:image", data.image);
    document.querySelectorAll('link[rel="canonical"], link[rel="alternate"][hreflang]').forEach((el) => el.remove());
    if (pub) {
      const setLink = (rel, href, hreflang) => {
        const el = document.createElement("link");
        el.rel = rel;
        el.href = href;
        if (hreflang) el.hreflang = hreflang;
        document.head.appendChild(el);
      };
      setLink("canonical", url);
      setLink("alternate", url, "ar");
      setLink("alternate", url, "x-default");
    }
    const orgId = data.origin + "/#organization";
    const websiteId = data.origin + "/#website";
    const graph = [
      {
        "@type": "EducationalOrganization",
        "@id": orgId,
        name: data.siteName,
        legalName: data.org.legalName,
        url: data.origin + "/",
        logo: data.origin + "/maram-real.png",
        image: data.image,
        email: data.org.email,
        telephone: data.org.telephone,
        address: { "@type": "PostalAddress", addressCountry: "EG" },
        areaServed: "SA",
      },
      {
        "@type": "WebSite",
        "@id": websiteId,
        url: data.origin + "/",
        name: data.siteName,
        inLanguage: "ar",
        publisher: { "@id": orgId },
      },
    ];
    const webPage = {
      "@type": "WebPage",
      "@id": url + "#webpage",
      url: url,
      name: page.title,
      description: page.description,
      isPartOf: { "@id": websiteId },
      inLanguage: "ar",
    };
    if (pub && path !== "/") {
      webPage.breadcrumb = {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "الرئيسية", item: data.origin + "/" },
          { "@type": "ListItem", position: 2, name: page.crumb || page.title, item: url },
        ],
      };
    }
    graph.push(webPage);
    if (path === "/") {
      graph.push({
        "@type": "FAQPage",
        "@id": data.origin + "/#faq",
        mainEntity: data.faqs.map((faq) => ({
          "@type": "Question",
          name: faq.q,
          acceptedAnswer: { "@type": "Answer", text: faq.a },
        })),
      });
    }
    let script = document.getElementById("seo-jsonld");
    if (!script) {
      script = document.createElement("script");
      script.id = "seo-jsonld";
      script.type = "application/ld+json";
      document.head.appendChild(script);
    }
    script.textContent = JSON.stringify({ "@context": "https://schema.org", "@graph": graph });
  })();`.replace(/<\/script/gi, "<\\/script");
}

export function noscriptHtml() {
  const home = resolveSeo("/");
  const links = PUBLIC_PAGES.map(
    (page) => `<a href="${page.path}">${escHtml(page.crumb)}</a>`,
  ).join(" · ");
  return `<noscript><div style="padding:24px;max-width:720px;margin:auto"><p>${escHtml(home.description)}</p><nav>${links}</nav></div></noscript>`;
}

export function robotsTxt() {
  return [
    "User-agent: *",
    "Allow: /",
    ...PRIVATE_PREFIXES.map((prefix) => `Disallow: ${prefix}`),
    "",
    `Sitemap: ${SITE_ORIGIN}/sitemap.xml`,
    "",
  ].join("\n");
}

export function sitemapXml() {
  const urls = PUBLIC_PAGES.map((page) =>
    [
      "  <url>",
      `    <loc>${pageUrl(page.path)}</loc>`,
      `    <lastmod>${SITEMAP_LASTMOD}</lastmod>`,
      `    <changefreq>${page.changefreq}</changefreq>`,
      `    <priority>${page.priority}</priority>`,
      "  </url>",
    ].join("\n"),
  ).join("\n");
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`;
}
