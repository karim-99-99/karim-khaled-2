import { useEffect, useMemo, useState } from "react";
import client from "../api/client";
import "./AdminWeekGrid.css";

const DAYS = ["السبت", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"];
const MONTHS = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split(" ");
const A0 = 9 * 60;
const A1 = 24 * 60;
const PX = 0.95;
const SEASON_END = "2027-06-15";

function riyadhToday() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Riyadh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

function addDays(iso, n) {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + n));
  return dt.toISOString().slice(0, 10);
}

function weekdayIndex(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 1) % 7;
}

function pythonWeekday(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7;
}

function saturdayOf(iso) {
  return addDays(iso, -weekdayIndex(iso));
}

function riyadhParts(value) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Riyadh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(value));
  const get = (type) => parts.find((p) => p.type === type)?.value;
  return {
    date: `${get("year")}-${get("month")}-${get("day")}`,
    minutes: Number(get("hour")) * 60 + Number(get("minute")),
  };
}

function clock(mins) {
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  const suffix = h < 12 || h === 24 ? "ص" : "م";
  const h12 = h % 12 || 12;
  return `${h12}:${String(m).padStart(2, "0")} ${suffix}`;
}

function rangeLabel(a, b) {
  return `${clock(a)} - ${clock(b)}`;
}

function dateLabel(iso) {
  const [, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}`;
}

function minutesOf(value) {
  const [h, m] = String(value || "00:00").split(":").map(Number);
  if (h === 24) return 24 * 60;
  return h * 60 + (m || 0);
}

function overlaps(a, b, c, d) {
  return a < d && b > c;
}

function apiError(err) {
  const data = err.response?.data || {};
  const start = data.start_time;
  if (Array.isArray(start)) return start[0];
  if (typeof start === "string") return start;
  if (Array.isArray(data) && data.length) return data[0];
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail.length) return data.detail[0];
  if (data.lesson) return Array.isArray(data.lesson) ? data.lesson[0] : data.lesson;
  return "تعذّر تنفيذ الطلب";
}

export default function AdminWeekGrid() {
  const today = riyadhToday();
  const [groups, setGroups] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [groupId, setGroupId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [week, setWeek] = useState(() => saturdayOf(riyadhToday()));
  const [day, setDay] = useState(() => riyadhToday());
  const [slots, setSlots] = useState([]);
  const [closed, setClosed] = useState([]);
  const [locks, setLocks] = useState([]);
  const [lessons, setLessons] = useState([]);
  const [duration, setDuration] = useState(60);
  const [pick, setPick] = useState(null);
  const [info, setInfo] = useState(null);
  const [lessonId, setLessonId] = useState("");
  const [extraTitle, setExtraTitle] = useState("");
  const [repeat, setRepeat] = useState(false);
  const [msg, setMsg] = useState("");
  const [bad, setBad] = useState("");
  const [clearAsk, setClearAsk] = useState(false);
  const [narrow, setNarrow] = useState(() => window.innerWidth <= 899);

  const group = groups.find((g) => String(g.id) === String(groupId));
  const link = (group?.teachers || []).find((t) => String(t.subject) === String(subjectId));
  const teacherId = link?.teacher_id;
  const days = useMemo(() => DAYS.map((_, i) => addDays(week, i)), [week]);

  function load() {
    client.get("/admin/groups/").then((res) => {
      const rows = res.data.results || res.data || [];
      setGroups(rows);
      setGroupId((current) => current || (rows[0] ? String(rows[0].id) : ""));
    });
    client.get("/sessions/").then((res) => setSessions(res.data.results || res.data || []));
    client.get("/admin/schedule-locks/").then((res) => setLocks(res.data.locks || [])).catch(() => setLocks([]));
  }

  useEffect(() => {
    load();
    const onResize = () => setNarrow(window.innerWidth <= 899);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    if (!teacherId) {
      setSlots([]);
      setClosed([]);
      return undefined;
    }
    let cancelled = false;
    client
      .get("/teacher/availability/", { params: { teacher: teacherId, week } })
      .then((res) => {
        if (cancelled) return;
        setSlots(res.data?.slots || []);
        setClosed(res.data?.closed || []);
      })
      .catch((err) => {
        if (!cancelled) {
          setSlots([]);
          setClosed([]);
          setBad(apiError(err));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [teacherId, week]);

  useEffect(() => {
    if (!subjectId) {
      setLessons([]);
      return undefined;
    }
    let cancelled = false;
    client.get(`/subjects/${subjectId}/lessons/`).then((res) => {
      if (!cancelled) setLessons(res.data.results || res.data || []);
    });
    return () => {
      cancelled = true;
    };
  }, [subjectId]);

  function sessionState(session) {
    const start = new Date(session.start_time).getTime();
    const end = start + (session.duration_minutes || 60) * 60000;
    const now = Date.now();
    if (now < start) return "next";
    if (now <= end) return "live";
    return "done";
  }

  function lockLabel(date, start, end) {
    const wd = pythonWeekday(date);
    for (const lock of locks) {
      if (!(lock.weekdays || []).map(Number).includes(wd)) continue;
      if (lock.starts_on && date < lock.starts_on) continue;
      if (lock.ends_on && date > lock.ends_on) continue;
      const a = minutesOf(lock.start_time);
      const b = minutesOf(lock.end_time);
      if (!overlaps(start, end, a, b)) continue;
      const ids = lock.groups || [];
      if (!ids.length) return "لكل المجموعات";
      if (ids.map(String).includes(String(groupId))) return "لهذه المجموعة";
    }
    return "";
  }

  function segments(date) {
    const own = sessions.filter((s) => String(s.group) === String(groupId) && riyadhParts(s.start_time).date === date);
    if (!subjectId) {
      return own.map((s) => {
        const a = riyadhParts(s.start_time).minutes;
        return { kind: "own", a, b: a + (s.duration_minutes || 60), session: s };
      });
    }
    const busy = sessions.filter((s) => {
      if (Number(s.teacher) !== Number(teacherId)) return false;
      if (String(s.group) === String(groupId)) return false;
      return riyadhParts(s.start_time).date === date;
    });
    const wd = pythonWeekday(date);
    const open = slots.filter((row) => Number(row.weekday) === wd);
    const shut = closed.filter((row) => Number(row.weekday) === wd);
    const bounds = new Set([A0, A1]);
    for (const s of [...own, ...busy]) {
      const a = riyadhParts(s.start_time).minutes;
      bounds.add(a);
      bounds.add(a + (s.duration_minutes || 60));
    }
    for (const row of [...open, ...shut]) {
      bounds.add(minutesOf(row.start_time));
      bounds.add(minutesOf(row.end_time) === 23 * 60 + 59 ? A1 : minutesOf(row.end_time));
    }
    for (const lock of locks) {
      bounds.add(minutesOf(lock.start_time));
      bounds.add(minutesOf(lock.end_time));
    }
    const points = [...bounds].filter((n) => n >= A0 && n <= A1).sort((a, b) => a - b);
    const out = [];
    for (let i = 0; i < points.length - 1; i += 1) {
      const a = points[i];
      const b = points[i + 1];
      const hit = (s) => {
        const start = riyadhParts(s.start_time).minutes;
        return overlaps(a, b, start, start + (s.duration_minutes || 60));
      };
      let seg;
      const ownHit = own.find(hit);
      const busyHit = busy.find(hit);
      const adminShut = shut.find((row) => overlaps(a, b, minutesOf(row.start_time), minutesOf(row.end_time)));
      const scope = lockLabel(date, a, b);
      const opened = open.some((row) => minutesOf(row.start_time) <= a && (minutesOf(row.end_time) >= b || String(row.end_time).startsWith("23:59")));
      if (ownHit) seg = { kind: "own", session: ownHit, a: riyadhParts(ownHit.start_time).minutes, b: riyadhParts(ownHit.start_time).minutes + (ownHit.duration_minutes || 60) };
      else if (busyHit) seg = { kind: "busy", session: busyHit, a, b };
      else if (date < today || date > SEASON_END) seg = { kind: "past", a, b };
      else if (adminShut || scope) seg = { kind: "shut", a, b, label: adminShut ? "من الإدارة" : scope };
      else if (!slots.length) seg = { kind: "shut", a, b, label: "المدرس ما حددش مواعيده" };
      else if (!opened) seg = { kind: "shut", a, b, label: "مقفول" };
      else if (b - a < duration) seg = { kind: "short", a, b };
      else seg = { kind: "free", a, b };
      const prev = out[out.length - 1];
      if (prev && prev.kind === seg.kind && prev.kind !== "own" && prev.kind !== "busy" && prev.b === a && prev.label === seg.label) prev.b = b;
      else out.push(seg);
    }
    return out;
  }

  function startsOn(date) {
    return segments(date)
      .filter((seg) => seg.kind === "free")
      .flatMap((seg) => {
        const list = [];
        for (let m = seg.a; m + duration <= seg.b; m += 30) list.push(m);
        return list;
      });
  }

  async function save() {
    if (!pick) return;
    const extra = lessonId === "extra";
    if (!extra && !lessonId) {
      setBad("اختر الدرس");
      return;
    }
    if (extra && !extraTitle.trim()) {
      setBad("عنوان الحصة الإضافية مطلوب");
      return;
    }
    const lesson = lessons.find((row) => String(row.id) === String(lessonId));
    const start = `${pick.date}T${String(Math.floor(pick.minutes / 60)).padStart(2, "0")}:${String(pick.minutes % 60).padStart(2, "0")}:00`;
    const payload = {
      group: Number(groupId),
      subject: Number(subjectId),
      lesson: extra ? null : Number(lessonId),
      title: extra ? "" : lesson?.title || "",
      title_override: extra ? extraTitle.trim() : "",
      session_type: extra ? "extra" : "foundation",
      start_time: start,
      duration_minutes: duration,
    };
    try {
      if (repeat && !extra && !pick.id) {
        const res = await client.post("/sessions/weekly/", payload);
        const skipped = (res.data.skipped || []).map((row) => `لن تُضاف حصة ${row.date}: ${row.reason}`).join(" ");
        setMsg(`تم حفظ ${res.data.count} حصص. ${skipped}`.trim());
      } else if (pick.id) {
        await client.patch(`/sessions/${pick.id}/`, payload);
        setMsg("تم نقل الحصة");
      } else {
        await client.post("/sessions/", payload);
        setMsg("تم حفظ الحصة");
      }
      setBad("");
      setPick(null);
      setRepeat(false);
      load();
    } catch (err) {
      setBad(apiError(err));
      setMsg("");
    }
  }

  async function removeSession(id) {
    try {
      await client.delete(`/sessions/${id}/`);
      setMsg("تم حذف الحصة");
      setBad("");
      setInfo(null);
      setPick(null);
      load();
    } catch (err) {
      setBad(apiError(err));
      setMsg("");
    }
  }

  function clockValue(mins) {
    return `${String(Math.floor(mins / 60)).padStart(2, "0")}:${String(mins % 60).padStart(2, "0")}:00`;
  }

  async function closePicked() {
    if (!teacherId || !pick) return;
    try {
      const current = await client.get("/admin/closed-windows/", { params: { teacher: teacherId, week } });
      const slotsNow = (current.data.slots || []).map((row) => ({
        weekday: row.weekday,
        start_time: row.start_time,
        end_time: row.end_time,
      }));
      slotsNow.push({
        weekday: pythonWeekday(pick.date),
        start_time: clockValue(pick.minutes),
        end_time: clockValue(pick.minutes + duration),
      });
      await client.put("/admin/closed-windows/", { teacher: teacherId, week, slots: slotsNow });
      setMsg("تم إغلاق الوقت");
      setBad("");
      setPick(null);
      load();
    } catch (err) {
      setBad(apiError(err));
      setMsg("");
    }
  }

  async function clearClosed() {
    if (!teacherId) return;
    if (!clearAsk) {
      setClearAsk(true);
      setMsg("مسح الإغلاق هيمسح كل الأوقات المقفولة للأسبوع ده. اضغط مرة ثانية للتأكيد.");
      return;
    }
    try {
      await client.put("/admin/closed-windows/", { teacher: teacherId, week, slots: [] });
      setClearAsk(false);
      setMsg("تم مسح الإغلاق");
      setBad("");
      load();
    } catch (err) {
      setBad(apiError(err));
      setMsg("");
    }
  }

  async function deleteVisible() {
    const visible = sessions.filter((row) => String(row.group) === String(groupId) && days.includes(riyadhParts(row.start_time).date));
    let deleted = 0;
    let lastError = "";
    for (const row of visible) {
      try {
        await client.delete(`/sessions/${row.id}/`);
        deleted += 1;
      } catch (err) {
        lastError = apiError(err);
      }
    }
    setMsg(`اتحذف ${deleted} من ${visible.length}`);
    setBad(deleted === visible.length ? "" : lastError || "بعض الحصص ما اتحذفتش");
    load();
  }

  const hours = [];
  for (let m = A0; m <= A1; m += 60) hours.push(m);
  const height = (A1 - A0) * PX;
  const box = (a, b) => ({ top: (a - A0) * PX + 1, height: Math.max(18, (b - a) * PX - 2) });

  return (
    <div className="wg">
      <div className="pick">
        <div>
          <span className="lb">المجموعة أو الطالب</span>
          <div className="ch">
            {groups.map((g) => (
              <button
                key={g.id}
                type="button"
                data-group={g.id}
                aria-pressed={String(g.id) === String(groupId)}
                onClick={() => {
                  setGroupId(String(g.id));
                  setSubjectId("");
                  setPick(null);
                  setInfo(null);
                  setMsg("");
                  setBad("");
                }}
              >
                {g.name}
                <small>{g.student_count === 1 ? "طالب فردي" : "مجموعة"}</small>
              </button>
            ))}
          </div>
        </div>
        <div>
          <span className="lb">المادة</span>
          <div className="ch">
            {(group?.teachers || []).map((t) => (
              <button
                key={`${t.subject}-${t.teacher_id}`}
                type="button"
                data-subject={t.subject}
                disabled={!t.teacher_id}
                aria-pressed={String(t.subject) === String(subjectId)}
                onClick={() => {
                  setSubjectId(String(t.subject));
                  setPick(null);
                  setInfo(null);
                  setMsg("");
                  setBad("");
                }}
              >
                {t.subject_name}
                <small>{t.teacher_id ? t.full_name : "بدون مدرس"}</small>
              </button>
            ))}
            {group && !(group.teachers || []).length ? <p>بدون مدرس</p> : null}
          </div>
        </div>
      </div>

      <div className="weekbar">
        <button type="button" className="ar" aria-label="الأسبوع السابق" onClick={() => setWeek(addDays(week, -7))}>›</button>
        <b>{dateLabel(days[0])} إلى {dateLabel(days[6])} {days[6].slice(0, 4)}</b>
        <button type="button" className="ar" aria-label="الأسبوع التالي" onClick={() => setWeek(addDays(week, 7))}>‹</button>
        <button type="button" className="btn sec" onClick={() => { setWeek(saturdayOf(today)); setDay(today); }}>هذا الأسبوع</button>
        {teacherId ? (
          <button type="button" className="btn sec" onClick={clearClosed}>{clearAsk ? "اضغط مرة ثانية لمسح الإغلاق" : "مسح الإغلاق"}</button>
        ) : null}
        {groupId ? (
          <button type="button" className="btn sec" onClick={deleteVisible}>حذف الحصص الظاهرة</button>
        ) : null}
        {subjectId ? (
          <div className="lg">
            <span><i className="k-free" />متاح</span>
            <span><i className="k-shut" />مقفول</span>
            <span><i className="k-busy" />مع مجموعة أخرى</span>
            <span><i className="k-own" />حصص المجموعة</span>
          </div>
        ) : null}
      </div>

      {msg ? <div className="al ok" role="status">{msg}</div> : null}
      {bad ? <div className="al bad" role="alert">{bad}</div> : null}
      {!subjectId && group ? <div className="al">هذه حصص {group.name} هذا الأسبوع. اختر المادة لتظهر الأوقات المتاحة.</div> : null}
      {subjectId && teacherId && slots.length === 0 ? <div className="al">المدرس ما حددش مواعيده للأسبوع ده.</div> : null}

      <div className="strip">
        {days.map((date, i) => {
          const free = subjectId ? startsOn(date).length : 0;
          const own = segments(date).some((seg) => seg.kind === "own");
          return (
            <button key={date} type="button" aria-pressed={date === day} onClick={() => setDay(date)}>
              <small>{DAYS[i].replace("ال", "")}</small>
              <b>{Number(date.slice(8))}</b>
              <i>{free ? "متاح" : own ? "حصة" : subjectId ? "مقفول" : "-"}</i>
            </button>
          );
        })}
      </div>

      <div className="lay">
        <div className="cal">
          <header className={!narrow || day === days[0] ? "sel" : ""} />
          {days.map((date, i) => (
            <header key={date} className={`${date === today ? "now" : ""} ${date === day ? "sel" : ""}`}>
              <b>{DAYS[i]}</b>
              <span>{dateLabel(date)}</span>
            </header>
          ))}
          <div className="ax" style={{ height }}>
            {hours.map((m) => (
              <span key={m} style={{ top: (m - A0) * PX }}>{clock(m).replace(":00", "")}</span>
            ))}
          </div>
          {days.map((date) => (
            <section key={date} className={`col ${date === day ? "sel" : ""}`} style={{ height, background: "repeating-linear-gradient(#e6edf4 0 1px, transparent 1px 57px)" }}>
              {segments(date).map((seg) => {
                const style = box(seg.kind === "own" || seg.kind === "busy" ? riyadhParts(seg.session.start_time).minutes : seg.a, seg.kind === "own" || seg.kind === "busy" ? riyadhParts(seg.session.start_time).minutes + (seg.session.duration_minutes || 60) : seg.b);
                if (seg.kind === "own") {
                  const state = sessionState(seg.session);
                  return (
                    <button
                      key={`own-${seg.session.id}`}
                      type="button"
                      className="bk own"
                      style={style}
                      onClick={() => {
                        setMsg("");
                        setBad("");
                        if (state === "next") {
                          setSubjectId(String(seg.session.subject));
                          setPick({ id: seg.session.id, date, minutes: riyadhParts(seg.session.start_time).minutes });
                          setLessonId(seg.session.lesson ? String(seg.session.lesson) : "extra");
                          setInfo(null);
                        } else {
                          setPick(null);
                          setInfo(seg.session);
                        }
                      }}
                    >
                      <b>{rangeLabel(riyadhParts(seg.session.start_time).minutes, riyadhParts(seg.session.start_time).minutes + (seg.session.duration_minutes || 60))}</b>
                      <span>{seg.session.subject_name}{state === "live" ? " (مباشر الآن)" : state === "done" ? " (انتهت)" : ""}</span>
                      <span>{seg.session.lesson_title || seg.session.title_override || seg.session.title}</span>
                    </button>
                  );
                }
                if (seg.kind === "busy") {
                  const a = riyadhParts(seg.session.start_time).minutes;
                  return (
                    <div key={`busy-${seg.session.id}-${seg.a}`} className="bk busy" style={style}>
                      <b>{rangeLabel(a, a + (seg.session.duration_minutes || 60))}</b>
                      مع {seg.session.group_name}
                    </div>
                  );
                }
                if (seg.kind === "free") {
                  return (
                    <button
                      key={`free-${date}-${seg.a}`}
                      type="button"
                      className="bk free"
                      data-free={`${date}-${seg.a}`}
                      style={style}
                      onClick={() => {
                        setInfo(null);
                        setBad("");
                        setPick({ date, minutes: seg.a });
                        setDay(date);
                        const scheduled = new Set(sessions.filter((s) => String(s.group) === String(groupId) && String(s.subject) === String(subjectId) && s.lesson).map((s) => s.lesson));
                        const next = lessons.find((row) => !scheduled.has(row.id));
                        setLessonId(next ? String(next.id) : "");
                      }}
                    >
                      <b>متاح</b>
                      {rangeLabel(seg.a, seg.b)}
                    </button>
                  );
                }
                if (seg.kind === "short") {
                  return <div key={`short-${date}-${seg.a}`} className="bk short" style={style}><b>{rangeLabel(seg.a, seg.b)}</b>وقت قصير</div>;
                }
                if (seg.kind === "past") return <div key={`past-${date}-${seg.a}`} className="bk past" style={style} />;
                return (
                  <button
                    key={`shut-${date}-${seg.a}`}
                    type="button"
                    className="bk shut"
                    style={style}
                    onClick={() => {
                      setInfo(null);
                      setBad("");
                      setPick({ date, minutes: seg.a, closeOnly: true });
                      setDay(date);
                    }}
                  >
                    <b>مقفول</b>
                    {seg.b - seg.a >= 60 ? <span>{seg.label}</span> : null}
                  </button>
                );
              })}
            </section>
          ))}
        </div>

        <aside className="pan">
          {info ? (
            <>
              <h2>{sessionState(info) === "live" ? "حصة مباشرة الآن" : "حصة منتهية"}</h2>
              <p className="note">{info.subject_name} · {info.lesson_title || info.title}</p>
              <p className="note">لا يمكن تعديلها أو حذفها.</p>
              <button type="button" className="btn red w" onClick={() => removeSession(info.id)}>حذف الحصة</button>
            </>
          ) : !subjectId ? (
            <>
              <h2>إضافة حصة</h2>
              <p className="note">1. اختر المادة.<br />2. اضغط على وقت متاح في الجدول.<br />3. اختر الدرس واحفظ.</p>
            </>
          ) : !pick ? (
            <>
              <h2>{link?.subject_name} لـ {group?.name}</h2>
              <p className="note">المدرس: {link?.full_name}</p>
              <label className="fld"><span>مدة الحصة</span>
                <select value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
                  <option value={60}>ساعة</option>
                  <option value={90}>ساعة ونصف</option>
                  <option value={120}>ساعتان</option>
                </select>
              </label>
              <div className="al ok">اضغط على وقت متاح في الجدول لإضافة الحصة.</div>
            </>
          ) : (
            <>
              <h2>{link?.subject_name}</h2>
              <div className="when"><b>{DAYS[weekdayIndex(pick.date)]} {dateLabel(pick.date)}</b>من {rangeLabel(pick.minutes, pick.minutes + duration)}</div>
              <label className="fld"><span>تبدأ الساعة</span>
                <select value={pick.minutes} onChange={(e) => setPick({ ...pick, minutes: Number(e.target.value) })}>
                  {[...new Set([...startsOn(pick.date), pick.minutes])].sort((a, b) => a - b).map((m) => (
                    <option key={m} value={m}>{clock(m)}</option>
                  ))}
                </select>
              </label>
              <label className="fld"><span>الدرس</span>
                <select value={lessonId} onChange={(e) => setLessonId(e.target.value)}>
                  <option value="">اختر الدرس</option>
                  {lessons.map((row) => <option key={row.id} value={row.id}>{row.order_number}. {row.title}</option>)}
                  <option value="extra">حصة إضافية</option>
                </select>
              </label>
              {lessonId === "extra" ? (
                <label className="fld"><span>عنوان الحصة</span>
                  <input type="text" value={extraTitle} onChange={(e) => setExtraTitle(e.target.value)} />
                </label>
              ) : null}
              {!pick.id && lessonId !== "extra" ? (
                <label className="rp">
                  <input type="checkbox" checked={repeat} onChange={(e) => setRepeat(e.target.checked)} />
                  <span>كرّر الموعد كل أسبوع لباقي الدروس</span>
                </label>
              ) : null}
              {!pick.closeOnly ? <button type="button" className="btn w" onClick={save}>{pick.id ? "حفظ الموعد" : "إضافة الحصة"}</button> : null}
              {!pick.id ? <button type="button" className="btn sec w" onClick={closePicked}>إغلاق هذا الوقت</button> : null}
              {pick.id ? <button type="button" className="btn red w" onClick={() => removeSession(pick.id)}>حذف الحصة</button> : null}
              <button type="button" className="btn sec w" onClick={() => setPick(null)}>إلغاء</button>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}
