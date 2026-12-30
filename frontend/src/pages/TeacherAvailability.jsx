import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { resolveSubjectKey, subjectClass } from "../theme/subjects";
import "../styles/teacher-availability.css";

const ROW_H = 44;
const GRID_START = 9; // 09:00
const GRID_END = 24; // 24:00
const ROWS = GRID_END - GRID_START; // 11

/** Display order: Sat → Fri */
const DAY_COLS = [
  { weekday: 5, label: "السبت", window: "9 ص – 12 ص", openFrom: 9 },
  { weekday: 6, label: "الأحد", window: "9 ص – 12 ص", openFrom: 9 },
  { weekday: 0, label: "الاثنين", window: "9 ص – 12 ص", openFrom: 9 },
  { weekday: 1, label: "الثلاثاء", window: "9 ص – 12 ص", openFrom: 9 },
  { weekday: 2, label: "الأربعاء", window: "9 ص – 12 ص", openFrom: 9 },
  { weekday: 3, label: "الخميس", window: "9 ص – 12 ص", openFrom: 9 },
  { weekday: 4, label: "الجمعة", window: "9 ص – 12 ص", openFrom: 9 },
];

const DAY_NAME = {
  0: "الاثنين",
  1: "الثلاثاء",
  2: "الأربعاء",
  3: "الخميس",
  4: "الجمعة",
  5: "السبت",
  6: "الأحد",
};

const HOUR_LABELS = Array.from({ length: ROWS }, (_, i) => {
  const h = GRID_START + i;
  const h12 = h % 12 || 12;
  const suffix = h < 12 ? "ص" : "م";
  return `${h12}:00 ${suffix}`;
});

function parseHM(str) {
  const [h, m] = String(str).slice(0, 5).split(":").map(Number);
  return h * 60 + (m || 0);
}

function toHM(mins) {
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

function fmtLabel(hm) {
  const [hStr, mStr] = hm.split(":");
  let h = Number(hStr);
  const m = Number(mStr);
  const suffix = h < 12 ? "ص" : "م";
  const h12 = h % 12 || 12;
  return `${h12}:${String(m).padStart(2, "0")} ${suffix}`;
}

function arHours(n) {
  const h = Math.round(Number(n) || 0);
  if (h === 1) return "ساعة واحدة";
  if (h === 2) return "ساعتان";
  if (h >= 3 && h <= 10) return `${h} ساعات`;
  return `${h} ساعة`;
}

function hoursOf(slot) {
  return (parseHM(slot.end_time) - parseHM(slot.start_time)) / 60;
}

function isBad(slot) {
  return hoursOf(slot) < 2;
}

function mergeDaySlots(list) {
  const sorted = [...list].sort(
    (a, b) => parseHM(a.start_time) - parseHM(b.start_time),
  );
  const out = [];
  for (const s of sorted) {
    if (!out.length) {
      out.push({ ...s });
      continue;
    }
    const prev = out[out.length - 1];
    if (parseHM(s.start_time) <= parseHM(prev.end_time)) {
      if (parseHM(s.end_time) > parseHM(prev.end_time)) {
        prev.end_time = s.end_time;
      }
    } else {
      out.push({ ...s });
    }
  }
  return out;
}

function normalizeSlots(slots) {
  const byDay = {};
  for (const s of slots) {
    byDay[s.weekday] = byDay[s.weekday] || [];
    byDay[s.weekday].push(s);
  }
  const out = [];
  Object.keys(byDay).forEach((wd) => {
    mergeDaySlots(byDay[wd]).forEach((s) =>
      out.push({ weekday: Number(wd), start_time: s.start_time, end_time: s.end_time }),
    );
  });
  return out;
}

function openFromFor() {
  return 9;
}

function clampHour(weekday, hour) {
  const open = openFromFor();
  return Math.min(GRID_END, Math.max(open, hour));
}

let _uid = 1;
function uid() {
  return `s${_uid++}`;
}

function riyadhDate(d) {
  const key = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Riyadh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(d);
  const [y, m, day] = key.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, day));
}

function saturdayOf(d) {
  const utc = riyadhDate(d);
  const delta = (utc.getUTCDay() + 1) % 7;
  utc.setUTCDate(utc.getUTCDate() - delta);
  return utc;
}

function isoDate(utc) {
  return utc.toISOString().slice(0, 10);
}

function addDays(utc, n) {
  const next = new Date(utc);
  next.setUTCDate(next.getUTCDate() + n);
  return next;
}

export default function TeacherAvailability() {
  const { user } = useAuth();
  const [week, setWeek] = useState(() => saturdayOf(new Date()));
  const [slots, setSlots] = useState([]);
  const [closed, setClosed] = useState([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [period, setPeriod] = useState({ weekday: 5, start_time: "16:00", end_time: "18:00" });
  const [savedKey, setSavedKey] = useState("");
  const dragRef = useRef(null);
  const [draft, setDraft] = useState(null);

  const skin = subjectClass(
    resolveSubjectKey(user?.taught_subject_name || user?.taught_subject),
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadFailed(false);
    client
      .get("/teacher/availability/", { params: { week: isoDate(week) } })
      .then((res) => {
        if (cancelled) return;
        const rows = (res.data?.slots || []).map((s) => ({
          id: s.id || uid(),
          weekday: Number(s.weekday),
          start_time: String(s.start_time).slice(0, 5),
          end_time: String(s.end_time).slice(0, 5),
        }));
        const loaded = normalizeSlots(rows).map((s) => ({ ...s, id: uid() }));
        setSlots(loaded);
        setSavedKey(JSON.stringify(loaded.map(({ weekday, start_time, end_time }) => ({ weekday, start_time, end_time }))));
        setClosed(
          (res.data?.closed || []).map((s) => ({
            weekday: Number(s.weekday),
            start_time: String(s.start_time).slice(0, 5),
            end_time: String(s.end_time).slice(0, 5),
          })),
        );
      })
      .catch(() => {
        if (!cancelled) {
          setLoadFailed(true);
          setErr("تعذّر تحميل مواعيدك");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [week, reloadKey]);

  const badSlots = useMemo(() => slots.filter(isBad), [slots]);
  const canSave = badSlots.length === 0 && !busy && !loading && !loadFailed;
  const dirty = savedKey !== "" && JSON.stringify(slots.map(({ weekday, start_time, end_time }) => ({ weekday, start_time, end_time }))) !== savedKey;

  function changeWeek(next) {
    if (dirty && !window.confirm("عندك تعديلات لم تُحفظ")) return;
    setWeek(next);
  }

  useEffect(() => {
    const onLeave = (e) => {
      if (!dirty) return;
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onLeave);
    return () => window.removeEventListener("beforeunload", onLeave);
  }, [dirty]);
  const totalHours = useMemo(
    () => slots.reduce((sum, s) => sum + Math.max(0, hoursOf(s)), 0),
    [slots],
  );

  function updateSlots(next) {
    setSlots(normalizeSlots(next).map((s) => ({ ...s, id: s.id || uid() })));
  }

  function removeSlot(id) {
    setSlots((prev) => prev.filter((s) => s.id !== id));
  }

  function hourFromY(clientY, colEl) {
    const rect = colEl.getBoundingClientRect();
    const y = clientY - rect.top;
    const row = Math.floor(y / ROW_H);
    return GRID_START + Math.max(0, Math.min(ROWS - 1, row));
  }

  function hourLocked(weekday, hour) {
    return closed.some(
      (row) =>
        Number(row.weekday) === weekday &&
        Number(String(row.start_time).slice(0, 2)) <= hour &&
        Number(String(row.end_time).slice(0, 2)) > hour,
    );
  }

  function onColDown(e, weekday) {
    if (e.target.closest(".slot")) return;
    const col = e.currentTarget;
    const rawHour = hourFromY(e.clientY, col);
    if (hourLocked(weekday, rawHour)) {
      setErr("مقفول، من الإدارة");
      return;
    }
    const h0 = clampHour(weekday, rawHour);
    if (hourLocked(weekday, h0)) {
      setErr("مقفول، من الإدارة");
      return;
    }
    dragRef.current = { mode: "create", weekday, a: h0, b: h0 + 1, col };
    setDraft({ weekday, start: h0, end: h0 + 1 });
    e.preventDefault();
  }

  function onSlotResizeDown(e, slot, edge) {
    e.stopPropagation();
    e.preventDefault();
    const col = e.currentTarget.closest(".col");
    dragRef.current = {
      mode: "resize",
      edge,
      id: slot.id,
      weekday: slot.weekday,
      start: parseHM(slot.start_time) / 60,
      end: parseHM(slot.end_time) / 60,
      col,
    };
  }

  useEffect(() => {
    function onMove(e) {
      const d = dragRef.current;
      if (!d) return;
      const hour = clampHour(d.weekday, hourFromY(e.clientY, d.col));
      if (d.mode === "create") {
        const a = Math.min(d.a, hour);
        const b = Math.max(d.a, hour) + 1;
        setDraft({
          weekday: d.weekday,
          start: clampHour(d.weekday, a),
          end: Math.min(GRID_END, Math.max(clampHour(d.weekday, a) + 1, b)),
        });
      } else if (d.mode === "resize") {
        setSlots((prev) =>
          prev.map((s) => {
            if (s.id !== d.id) return s;
            let start = d.start;
            let end = d.end;
            if (d.edge === "top") {
              start = Math.min(hour, end - 1);
              start = clampHour(d.weekday, start);
            } else {
              end = Math.max(hour + 1, start + 1);
              end = Math.min(GRID_END, end);
            }
            return {
              ...s,
              start_time: toHM(start * 60),
              end_time: toHM(end * 60),
            };
          }),
        );
      }
    }
    function onUp() {
      const d = dragRef.current;
      if (!d) return;
      if (d.mode === "create" && draft) {
        const start = draft.start;
        const end = Math.max(draft.end, start + 1);
        setSlots((prev) =>
          normalizeSlots([
            ...prev,
            {
              id: uid(),
              weekday: draft.weekday,
              start_time: toHM(start * 60),
              end_time: toHM(end * 60),
            },
          ]).map((s) => ({ ...s, id: s.id || uid() })),
        );
      } else if (d.mode === "resize") {
        setSlots((prev) =>
          normalizeSlots(prev).map((s) => ({ ...s, id: s.id || uid() })),
        );
      }
      dragRef.current = null;
      setDraft(null);
    }
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, [draft]);

  async function save() {
    if (!canSave) return;
    setBusy(true);
    setMsg("");
    setErr("");
    try {
      const { data } = await client.put("/teacher/availability/", {
        week: isoDate(week),
        slots: normalizeSlots(slots).map(({ weekday, start_time, end_time }) => ({
          weekday,
          start_time: `${start_time}:00`,
          end_time: `${end_time}:00`,
        })),
      });
      const rows = Array.isArray(data) ? data : data?.slots || [];
      setSlots(
        rows.map((s) => ({
          id: uid(),
          weekday: Number(s.weekday),
          start_time: String(s.start_time).slice(0, 5),
          end_time: String(s.end_time).slice(0, 5),
        })),
      );
      setSavedKey(JSON.stringify(rows.map((s) => ({
        weekday: Number(s.weekday),
        start_time: String(s.start_time).slice(0, 5),
        end_time: String(s.end_time).slice(0, 5),
      }))));
      if (data?.warning) setErr(data.warning);
      else setMsg("تم حفظ مواعيدك المتاحة ✓");
    } catch (e) {
      const d = e.response?.data;
      const detail =
        typeof d === "string"
          ? d
          : d?.detail ||
            (Array.isArray(d) ? d.join(" ") : null) ||
            (d && typeof d === "object"
              ? Object.values(d).flat().join(" ")
              : null) ||
            "تعذّر الحفظ";
      setErr(detail);
    } finally {
      setBusy(false);
    }
  }

  function slotStyle(slot) {
    const startH = parseHM(slot.start_time) / 60;
    const endH = parseHM(slot.end_time) / 60;
    const top = (startH - GRID_START) * ROW_H;
    const height = (endH - startH) * ROW_H;
    return { top, height };
  }

  return (
    <div className={`tav ${skin}`}>
      <div className="ph">
        <h1>حصصي</h1>
        <span className="mut">
          {user?.taught_subject_name
            ? `مدرس ${user.taught_subject_name}`
            : "مدرس"}
        </span>
      </div>
      <div className="tabs">
        <Link to="/teacher/schedule">جدول الحصص</Link>
        <span className="on">مواعيدي المتاحة</span>
        <Link to="/teacher/schedule?tab=past">الحصص السابقة</Link>
      </div>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginBottom: 14 }}>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={busy || loading}
          onClick={async () => {
            setErr("");
            setMsg("");
            setBusy(true);
            try {
              const prev = isoDate(addDays(week, -7));
              const res = await client.get("/teacher/availability/", {
                params: { week: prev },
              });
              const rows = (res.data?.slots || []).map((s) => ({
                id: uid(),
                weekday: Number(s.weekday),
                start_time: String(s.start_time).slice(0, 5),
                end_time: String(s.end_time).slice(0, 5),
              }));
              if (!rows.length) {
                setErr("لا مواعيد في الأسبوع الماضي لنسخها");
                return;
              }
              setSlots(normalizeSlots(rows).map((s) => ({ ...s, id: uid() })));
              setMsg("تم نسخ مواعيد الأسبوع الماضي — احفظ لحفظها لهذا الأسبوع");
            } catch {
              setErr("تعذّر نسخ مواعيد الأسبوع الماضي");
            } finally {
              setBusy(false);
            }
          }}
        >
          نسخ مواعيد الأسبوع الماضي
        </button>
        <div className="week-nav">
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => changeWeek(addDays(week, -7))}>
            الأسبوع السابق
          </button>
          <strong>
            {isoDate(week)} — {isoDate(addDays(week, 6))}
          </strong>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => changeWeek(addDays(week, 7))}>
            الأسبوع التالي
          </button>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => changeWeek(saturdayOf(new Date()))}>
          هذا الأسبوع
        </button>
      </div>
      {closed.length > 0 && (
        <div className="banner" style={{ marginBottom: 12 }}>
          الإدارة أغلقت:{" "}
          {closed
            .map((row) => `${DAY_NAME[row.weekday] || ""} ${row.start_time}–${row.end_time}`)
            .join("، ")}
          . لا تُجدول حصص داخلها.
        </div>
      )}

      {msg && <div className="banner-ok">{msg}</div>}
      {err && <div className="banner-err">{err}</div>}
      {loadFailed && (
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => setReloadKey((n) => n + 1)}>
          إعادة المحاولة
        </button>
      )}
      {loading && <div className="spinner">جاري التحميل…</div>}

      {!loading && !loadFailed && (
        <div className="card" style={{ padding: 16, marginBottom: 14 }}>
          <h2 style={{ fontSize: 18, marginTop: 0 }}>إضافة فترة</h2>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "end" }}>
            <label>
              اليوم
              <select
                value={period.weekday}
                onChange={(e) => setPeriod({ ...period, weekday: Number(e.target.value) })}
              >
                {DAY_COLS.map((d) => (
                  <option key={d.weekday} value={d.weekday}>{d.label}</option>
                ))}
              </select>
            </label>
            <label>
              من الساعة
              <input type="time" value={period.start_time} onChange={(e) => setPeriod({ ...period, start_time: e.target.value })} />
            </label>
            <label>
              لحد الساعة
              <input type="time" value={period.end_time} onChange={(e) => setPeriod({ ...period, end_time: e.target.value })} />
            </label>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                setSlots((prev) =>
                  normalizeSlots([
                    ...prev,
                    { id: uid(), weekday: period.weekday, start_time: period.start_time, end_time: period.end_time },
                  ]).map((s) => ({ ...s, id: s.id || uid() })),
                );
              }}
            >
              إضافة فترة
            </button>
          </div>
          <ul style={{ marginTop: 12 }}>
            {slots.map((s) => (
              <li key={s.id} style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 6 }}>
                <span>
                  {(DAY_COLS.find((d) => d.weekday === s.weekday) || {}).label} {s.start_time} – {s.end_time}
                </span>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setSlots((prev) => prev.filter((row) => row.id !== s.id))}>
                  حذف
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!loading && !loadFailed && (
        <div className="lay">
          <div className="card">
            <div className="card-h">
              <h2>حدد الأوقات المتاحة لك للشرح</h2>
              <span className="tz">🕐 بتوقيت السعودية (مكة المكرمة)</span>
            </div>
            <div className="rules">
              <span>
                📌 كل فترة لا تقل عن <b>ساعتين متتاليتين</b>
              </span>
              <span>
                📅 الجمعة والسبت: <b>9 ص – 12 ص</b>
              </span>
              <span>
                📅 كل الأيام: <b>9 ص – 12 ص</b> · الأفضل من 4 م إلى 11 م
              </span>
            </div>

            <div className="calwrap">
              <div className="cal">
                <div />
                {DAY_COLS.map((d) => (
                  <div key={d.weekday} className="hd">
                    {d.label}
                    <small>{d.window}</small>
                  </div>
                ))}
                <div className="hours">
                  {HOUR_LABELS.map((lbl) => (
                    <span key={lbl}>{lbl}</span>
                  ))}
                </div>
                {DAY_COLS.map((d) => {
                  const offH = d.openFrom - GRID_START;
                  const daySlots = slots.filter((s) => s.weekday === d.weekday);
                  return (
                    <div
                      key={d.weekday}
                      className="col"
                      onPointerDown={(e) => onColDown(e, d.weekday)}
                    >
                      {Array.from({ length: ROWS }, (_, i) => {
                        const hour = GRID_START + i;
                        const locked = closed.some(
                          (row) =>
                            Number(row.weekday) === d.weekday &&
                            Number(String(row.start_time).slice(0, 2)) <= hour &&
                            Number(String(row.end_time).slice(0, 2)) > hour,
                        );
                        return (
                          <i
                            key={i}
                            title={locked ? "مقفول، من الإدارة" : hour >= 16 && hour < 23 ? "الأفضل" : ""}
                            style={locked ? { background: "#d1d5db" } : hour >= 16 && hour < 23 ? { background: "rgba(22,163,74,0.12)" } : undefined}
                          />
                        );
                      })}
                      {offH > 0 && (
                        <div
                          className="off"
                          style={{ height: offH * ROW_H }}
                        />
                      )}
                      {daySlots.map((s) => {
                        const bad = isBad(s);
                        const style = slotStyle(s);
                        const label = bad
                          ? `${arHours(hoursOf(s))} ⚠`
                          : `${fmtLabel(s.start_time)} – ${fmtLabel(s.end_time)}`;
                        return (
                          <div
                            key={s.id}
                            className={`slot${bad ? " bad" : ""}`}
                            style={style}
                          >
                            <button
                              type="button"
                              className="x"
                              onClick={(e) => {
                                e.stopPropagation();
                                removeSlot(s.id);
                              }}
                              aria-label="حذف"
                            >
                              ×
                            </button>
                            <div
                              className="handle top"
                              onPointerDown={(e) =>
                                onSlotResizeDown(e, s, "top")
                              }
                            />
                            {label}
                            <div
                              className="handle bot"
                              onPointerDown={(e) =>
                                onSlotResizeDown(e, s, "bot")
                              }
                            />
                          </div>
                        );
                      })}
                      {draft && draft.weekday === d.weekday && (
                        <div
                          className="draft"
                          style={{
                            top: (draft.start - GRID_START) * ROW_H,
                            height: (draft.end - draft.start) * ROW_H,
                          }}
                        />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="legend">
              <span>
                <i
                  style={{
                    background: "#dcfce7",
                    border: "2px solid #22c55e",
                  }}
                />
                متاح{" "}
                <i
                  style={{
                    background: "#fff",
                    border: "1px solid #ccd",
                    marginRight: 14,
                  }}
                />
                غير متاح{" "}
                <i
                  style={{
                    background:
                      "repeating-linear-gradient(45deg,#e3e6ea 0 3px,#f6f7f9 3px 6px)",
                    marginRight: 14,
                  }}
                />
                خارج أوقات الشرح
              </span>
              <b style={{ color: "var(--brand)" }}>اضغط واسحب لتحديد فترة</b>
            </div>
          </div>

          <div className="card side">
            <div className="card-h">
              <h2>فتراتي المتاحة</h2>
              <span className="pill">{arHours(totalHours)}</span>
            </div>
            {slots.length === 0 && (
              <p className="mut">لم تُحدَّد فترات بعد — اسحب على الجدول.</p>
            )}
            {[...slots]
              .sort(
                (a, b) =>
                  a.weekday - b.weekday ||
                  parseHM(a.start_time) - parseHM(b.start_time),
              )
              .map((s) => (
                <div
                  key={s.id}
                  className={`it${isBad(s) ? " bad" : ""}`}
                >
                  <span>
                    {DAY_NAME[s.weekday]} · {fmtLabel(s.start_time)} –{" "}
                    {fmtLabel(s.end_time)}
                  </span>
                  <small>
                    {isBad(s)
                      ? "ساعة واحدة ⚠"
                      : `${hoursOf(s)} ساعات`}
                  </small>
                </div>
              ))}

            {badSlots.map((s) => (
              <div key={`err-${s.id}`} className="err">
                <b>
                  ⚠ {DAY_NAME[s.weekday]} {fmtLabel(s.start_time)} –{" "}
                  {fmtLabel(s.end_time)}
                </b>
                <br />
                ساعة واحدة فقط. يجب أن تكون الفترة ساعتين متتاليتين على الأقل.
              </div>
            ))}

            <div className="info">
              ℹ️ يمكن للإدارة إضافة حصص لمجموعاتك في هذه الفترات فقط.
            </div>

            <button
              type="button"
              className={`btn${canSave ? "" : " dis"}`}
              disabled={!canSave}
              onClick={save}
            >
              {busy ? "جاري الحفظ…" : "حفظ المواعيد"}
            </button>
            {!canSave && badSlots.length > 0 && (
              <p className="save-hint">
                صحّح الفترة غير المكتملة لتتمكن من الحفظ
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
