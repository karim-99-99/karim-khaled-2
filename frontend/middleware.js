const APP_PREFIXES = [
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/complete-profile",
  "/activate",
  "/profile",
  "/auth/",
  "/about",
  "/pricing",
  "/terms",
  "/privacy",
  "/refund-policy",
  "/contact",
  "/courses",
  "/lessons/",
  "/sections/",
  "/tests",
  "/exam/",
  "/results",
  "/schedule",
  "/subscription",
  "/daily-tasks",
  "/smart-plan",
  "/teacher",
  "/admin",
];

function knownAppPath(pathname) {
  if (pathname === "/" || pathname === "/index.html") return true;
  if (pathname.includes(".")) return true;
  if (pathname.startsWith("/api")) return true;
  return APP_PREFIXES.some(
    (prefix) =>
      pathname === prefix ||
      pathname === prefix.replace(/\/$/, "") ||
      pathname.startsWith(prefix.endsWith("/") ? prefix : `${prefix}/`),
  );
}

export default function middleware(request) {
  const url = new URL(request.url);
  if (knownAppPath(url.pathname)) return;
  return new Response(
    "<!doctype html><html lang=\"ar\" dir=\"rtl\"><meta charset=\"utf-8\"><title>الصفحة غير موجودة</title><body><h1>الصفحة غير موجودة</h1><p>الرابط غير صحيح، أو الصفحة نُقلت.</p><p><a href=\"/\">العودة للرئيسية</a></p></body></html>",
    { status: 404, headers: { "content-type": "text/html; charset=utf-8" } },
  );
}

export const config = {
  matcher: ["/((?!api/).*)"],
};
