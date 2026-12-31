/**
 * Format session datetime with Gregorian + Hijri (Islamic) calendars.
 */

const TZ = "Asia/Riyadh";

const HIJRI_OPTS = {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: TZ,
  numberingSystem: "latn",
  calendar: "islamic-umalqura",
};

const TIME_OPTS = {
  hour: "2-digit",
  minute: "2-digit",
  hour12: true,
  timeZone: TZ,
  numberingSystem: "latn",
};

function riyadhDayKey(date) {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

function dayLabelFor(date, now = new Date()) {
  const day = riyadhDayKey(date);
  if (day === riyadhDayKey(now)) return "اليوم";
  const tomorrow = new Date(now.getTime() + 24 * 60 * 60 * 1000);
  if (day === riyadhDayKey(tomorrow)) return "غدًا";
  return date.toLocaleDateString("ar-EG", { weekday: "long", timeZone: TZ });
}

function hijriDate(date) {
  const locales = [
    "ar-SA-u-ca-islamic-umalqura-nu-latn",
    "ar-SA-u-ca-islamic-umalqura",
  ];
  for (const locale of locales) {
    try {
      const raw = date.toLocaleDateString(locale, HIJRI_OPTS);
      if (raw) return raw;
    } catch {
      /* try the next Umm al-Qura locale */
    }
  }
  return "";
}

/** Strip locale هـ / ه then add a single هـ. */
function withSingleHijriMark(raw) {
  const cleaned = String(raw || "")
    .replace(/\s*هـ?\.?\s*$/u, "")
    .trim();
  return cleaned ? `${cleaned} هـ` : "";
}

export function formatSessionWhen(iso, { withWeekday = true } = {}) {
  if (!iso) {
    return {
      weekday: "",
      gregorian: "—",
      hijri: "",
      time: "",
      line: "—",
    };
  }
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) {
    return {
      weekday: "",
      gregorian: "—",
      hijri: "",
      time: "",
      line: "—",
    };
  }

  const weekday = d.toLocaleDateString("ar", { weekday: "long", timeZone: TZ });
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: TZ,
    year: "numeric",
    month: "numeric",
    day: "numeric",
  }).formatToParts(d);
  const part = (type) => parts.find((row) => row.type === type)?.value || "";
  const months = ["", "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
  const gregorianDate = `${Number(part("day"))} ${months[Number(part("month"))]} ${part("year")}`;
  const gregorian = withWeekday ? `${weekday}، ${gregorianDate}` : gregorianDate;
  const hijri = withSingleHijriMark(hijriDate(d));
  const time = d
    .toLocaleTimeString("ar-u-nu-latn", TIME_OPTS)
    .replace(/[\u00a0\u202f]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const dayLabel = dayLabelFor(d);
  const timeLine = [dayLabel, time].filter(Boolean).join(" ");

  const line = hijri
    ? `${weekday} · ${time} · ${hijri} · ${gregorianDate}`
    : `${weekday} · ${time} · ${gregorianDate}`;

  return {
    weekday,
    gregorian: gregorianDate,
    gregorianFull: gregorian,
    hijri,
    time,
    dayLabel,
    timeLine,
    line,
  };
}

const ARAB_DIGITS = "٠١٢٣٤٥٦٧٨٩";

/** Value for <input type="datetime-local"> in Asia/Riyadh, not browser local. */
export function toDatetimeLocalValue(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16);
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(d);
  const get = (type) => parts.find((p) => p.type === type)?.value || "";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

/**
 * Treat datetime-local wall time as Asia/Riyadh and send UTC ISO.
 * Avoids Egypt-browser local offset leaking into the API.
 */
export function riyadhDatetimeLocalToIso(localValue) {
  if (!localValue) return null;
  const [datePart, timePart] = String(localValue).split("T");
  if (!datePart || !timePart) return null;
  const [y, m, d] = datePart.split("-").map(Number);
  const [hh, mm] = timePart.split(":").map(Number);
  if (![y, m, d, hh].every((n) => Number.isFinite(n))) return null;
  const dt = new Date(Date.UTC(y, m - 1, d, hh - 3, mm || 0, 0));
  return dt.toISOString();
}

/** Hint under admin time fields: Egypt clock for the same instant (winter offset). */
export function egyptClockHintFromRiyadhLocal(localValue) {
  const iso = riyadhDatetimeLocalToIso(localValue);
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const time = d.toLocaleTimeString("en-GB", {
    timeZone: "Africa/Cairo",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  return `يقابل تقريباً ${time} بتوقيت مصر (للمراجعة)`;
}

export function toArabicDigits(value) {
  return String(value ?? "").replace(/\d/g, (digit) => ARAB_DIGITS[digit] || digit);
}

export function sessionTeacherName(session) {
  const raw = session?.teacher_name;
  const text = typeof raw === "string" ? raw.trim() : "";
  if (!text || text === "[object Object]") return "";
  return text;
}

export function sessionDisplayTitle(s) {
  if (!s) return "";
  return (s.display_title || s.title || s.subject_name || "").trim();
}

/**
 * Status from the clock so «مباشر الآن» cannot linger after duration ends,
 * even if the API status was left on live.
 */
export function effectiveSessionStatus(session, now = new Date()) {
  if (!session) return "scheduled";
  if (session.status === "done") return "done";
  const start = new Date(session.start_time);
  if (Number.isNaN(start.getTime())) return session.status || "scheduled";
  const mins = Number(session.duration_minutes) || 60;
  const end = new Date(start.getTime() + mins * 60_000);
  if (now < start) return "scheduled";
  if (now <= end) return "live";
  return "done";
}

/** Minutes before start when teachers may open the room (QA #18). */
export const JOIN_OPEN_BEFORE_MS = 10 * 60_000;

/**
 * Join CTA state shared by schedule / home (Critical #18).
 * Students: only after teacher joined. Teachers: from 10 minutes before start.
 */
export function sessionJoinUi(session, { role = "student", now = new Date() } = {}) {
  if (!session) {
    return { canJoin: false, hint: "", ended: true };
  }
  const status = effectiveSessionStatus(session, now);
  const ended = status === "done";
  if (ended) {
    return { canJoin: false, hint: "انتهت الحصة", ended: true };
  }

  const start = new Date(session.start_time);
  const when = formatSessionWhen(session.start_time);
  const startsLabel =
    when.weekday && when.time ? `تبدأ ${when.weekday} ${when.time}` : "لم تبدأ بعد";

  if (role === "teacher" || role === "admin") {
    if (role === "admin") {
      return { canJoin: true, hint: "", ended: false };
    }
    const opensAt = Number.isNaN(start.getTime())
      ? null
      : new Date(start.getTime() - JOIN_OPEN_BEFORE_MS);
    if (opensAt && now >= opensAt) {
      return { canJoin: true, hint: "", ended: false };
    }
    return {
      canJoin: false,
      hint: "يُفعَّل قبل الموعد بـ 10 دقائق",
      ended: false,
      startsLabel,
    };
  }

  // Student (brief 1.3)
  if (session.teacher_joined_zoom || session.can_join) {
    return { canJoin: true, hint: "", ended: false };
  }
  if (!Number.isNaN(start.getTime()) && now >= start) {
    return { canJoin: false, hint: "ستبدأ قريبًا", ended: false, startsLabel };
  }
  return {
    canJoin: false,
    hint: session.join_hint || startsLabel,
    ended: false,
    startsLabel,
  };
}

export function statusLabel(status) {
  if (status === "live") return "مباشر الآن";
  if (status === "done") return "منتهية";
  return "مجدولة";
}

