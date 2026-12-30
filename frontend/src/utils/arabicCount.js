export function arabicCount(n, one, two, few, many) {
  const value = Number(n) || 0;
  if (value === 0) return many.zero || `لا ${many.noun || ""}`.trim();
  if (value === 1) return one;
  if (value === 2) return two;
  if (value >= 3 && value <= 10) return `${value} ${few}`;
  return `${value} ${many.noun || few}`;
}

export function classesTodayLabel(n) {
  const value = Number(n) || 0;
  if (value === 0) return "لا حصص اليوم";
  if (value === 1) return "حصة واحدة اليوم";
  if (value === 2) return "حصتان اليوم";
  if (value >= 3 && value <= 10) return `${value} حصص اليوم`;
  return `${value} حصة اليوم`;
}

export function groupsLabel(n) {
  const value = Number(n) || 0;
  if (value === 0) return "لا مجموعات";
  if (value === 1) return "مجموعة واحدة";
  if (value === 2) return "مجموعتان";
  if (value >= 3 && value <= 10) return `${value} مجموعات`;
  return `${value} مجموعة`;
}

export function lateStudentsLabel(n) {
  const value = Number(n) || 0;
  if (value === 0) return "لا يوجد متأخرون";
  if (value === 1) return "طالب واحد متأخر";
  if (value === 2) return "طالبان متأخران";
  if (value >= 3 && value <= 10) return `${value} طلاب متأخرين`;
  return `${value} طالبًا متأخرًا`;
}
