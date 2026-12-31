const MONTHS = [
  "يناير",
  "فبراير",
  "مارس",
  "أبريل",
  "مايو",
  "يونيو",
  "يوليو",
  "أغسطس",
  "سبتمبر",
  "أكتوبر",
  "نوفمبر",
  "ديسمبر",
];

function riyadhParts(value) {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Riyadh",
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).formatToParts(date);
  const get = (type) => parts.find((part) => part.type === type)?.value || "";
  return {
    day: Number(get("day")),
    month: Number(get("month")),
    year: get("year"),
    hour: get("hour"),
    minute: get("minute"),
    dayPeriod: get("dayPeriod"),
  };
}

/** Date-only values stay on the written calendar day. */
export function formatDay(value) {
  if (!value) return "";
  const raw = String(value);
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    const [year, month, day] = raw.split("-").map(Number);
    return `${day} ${MONTHS[month - 1]} ${year}`;
  }
  const parts = riyadhParts(value);
  if (!parts) return raw;
  return `${parts.day} ${MONTHS[parts.month - 1]} ${parts.year}`;
}

export function formatDayTime(value) {
  const day = formatDay(value);
  if (!day) return "";
  const parts = riyadhParts(value);
  if (!parts) return day;
  const suffix = parts.dayPeriod === "PM" ? "م" : "ص";
  return `${day}، ${parts.hour}:${parts.minute} ${suffix}`;
}

export function formatMoney(amount) {
  const n = Number(amount);
  if (!Number.isFinite(n)) return `${amount} ريال`;
  const text = Number.isInteger(n) ? String(n) : n.toFixed(2);
  return `${text} ريال`;
}
