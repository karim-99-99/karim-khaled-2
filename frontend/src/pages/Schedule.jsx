import { useCallback, useEffect, useMemo, useState } from "react";
import client from "../api/client";
import { resolveSubjectKey } from "../theme/subjects";
import { joinLiveSession } from "../utils/joinLiveSession";
import {
  effectiveSessionStatus,
  formatSessionWhen,
  sessionDisplayTitle,
} from "../utils/sessionDate";

const DAY_NAMES = ["السبت", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"];

function riyadhKey(value) {
  const date = value instanceof Date ? value : new Date(value);
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Riyadh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

function saturdayOfKey(key) {
  const [y, m, d] = key.split("-").map(Number);
  const utc = new Date(Date.UTC(y, m - 1, d));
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

export default function Schedule() {
  const [sessions, setSessions] = useState([]);
  const [week, setWeek] = useState(() => saturdayOfKey(riyadhKey(new Date())));
  const [loading, setLoading] = useState(true);
  const [joinMsg, setJoinMsg] = useState("");
  const [joiningId, setJoiningId] = useState(null);

  const load = useCallback(() => {
    let hadCache = false;
    try {
      const raw = sessionStorage.getItem("zad_sessions_cache_v1");
      if (raw) {
        const list = JSON.parse(raw);
        if (Array.isArray(list)) {
          setSessions(list);
          setLoading(false);
          hadCache = true;
        }
      }
    } catch {
      /* ignore */
    }
    if (!hadCache) setLoading(true);
    client
      .get("/sessions/")
      .then((res) => {
        const list = res.data.results || res.data || [];
        setSessions(list);
        try {
          sessionStorage.setItem("zad_sessions_cache_v1", JSON.stringify(list));
        } catch {
          /* ignore */
        }
      })
      .catch(() => {
        if (!hadCache) setSessions([]);
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const days = useMemo(() => {
    const keys = Array.from({ length: 7 }, (_, i) => isoDate(addDays(week, i)));
    return keys.map((key, index) => ({
      key,
      label: DAY_NAMES[index],
      sessions: sessions
        .filter((s) => s.start_time && riyadhKey(s.start_time) === key)
        .sort((a, b) => String(a.start_time).localeCompare(String(b.start_time))),
    }));
  }, [sessions, week]);

  return (
    <div>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
          flexWrap: "wrap",
          marginBottom: 24,
        }}
      >
        <h1 style={{ fontSize: 32, margin: 0 }}>جدول الحصص</h1>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setWeek((w) => addDays(w, -7))}>
            الأسبوع السابق
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setWeek(saturdayOfKey(riyadhKey(new Date())))}>
            هذا الأسبوع
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setWeek((w) => addDays(w, 7))}>
            الأسبوع التالي
          </button>
        </div>
      </div>
      <p style={{ color: "var(--text-muted)", marginTop: -12 }}>
        {isoDate(week)} — {isoDate(addDays(week, 6))} · توقيت السعودية
      </p>

      {joinMsg && <div className="banner" style={{ marginBottom: 12 }}>{joinMsg}</div>}
      {loading && <p style={{ color: "var(--text-muted)" }}>جاري التحميل…</p>}

      {!loading &&
        days.map((day) => (
          <section key={day.key} style={{ marginBottom: 18 }}>
            <h2 style={{ fontSize: 18, margin: "0 0 8px" }}>
              {day.label}
              <span style={{ color: "var(--text-muted)", fontWeight: 500, marginInlineStart: 8 }}>
                {day.sessions.length ? `${day.sessions.length} حصص` : "لا حصص"}
              </span>
            </h2>
            {day.sessions.map((s) => {
              const when = formatSessionWhen(s.start_time);
              const subjectKey = resolveSubjectKey(s);
              const status = effectiveSessionStatus(s);
              const lessonTitle = sessionDisplayTitle(s);
              const ended = status === "done";
              return (
                <div
                  key={s.id}
                  className="card session-card session-skin"
                  data-subject={subjectKey}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 20,
                    padding: 20,
                    marginBottom: 12,
                  }}
                >
                  <div className="session-number" aria-label={`الحصة رقم ${s.session_number}`}>
                    {s.session_number ?? "—"}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="session-date session-date--stack">
                      <div className="session-date__dayline">
                        <span className="session-date__weekday">{when.weekday}</span>
                        {when.time ? <span className="session-date__time">{when.time}</span> : null}
                        {(s.is_extra || s.session_type === "extra") && (
                          <span className="badge">حصة إضافية</span>
                        )}
                        {status === "live" && <span className="badge badge-live">مباشر الآن</span>}
                        {ended && <span className="badge">منتهية</span>}
                      </div>
                      {when.hijri ? <div className="session-date__hijri">{when.hijri}</div> : null}
                      <div className="session-date__gregorian">{when.gregorian}</div>
                      <div className="session-date__names">
                        <span className="session-date__subject">{s.subject_name}</span>
                        {s.group_name ? (
                          <>
                            <span className="session-date__sep">·</span>
                            <span>{s.group_name}</span>
                          </>
                        ) : null}
                        {lessonTitle && lessonTitle !== s.subject_name ? (
                          <>
                            <span className="session-date__sep">·</span>
                            <span className="session-card__title session-date__lesson">{lessonTitle}</span>
                          </>
                        ) : null}
                      </div>
                    </div>
                    {ended ? (
                      <div style={{ marginTop: 8 }}>
                        {s.my_attendance === "present" && <span className="badge badge-present">حاضر</span>}
                        {s.my_attendance === "absent" && <span className="badge badge-absent">غائب</span>}
                        {s.my_attendance == null && (
                          <span className="badge" style={{ opacity: 0.75 }}>لم يُسجَّل الحضور بعد</span>
                        )}
                      </div>
                    ) : s.teacher_joined_zoom ? (
                      <div style={{ marginTop: 8 }}>
                        <span className="badge badge-present">المدرس داخل الحصة ✓</span>
                      </div>
                    ) : (
                      <div style={{ marginTop: 8 }}>
                        <span className="badge" style={{ opacity: 0.75 }}>المدرس لم يدخل الحصة بعد</span>
                      </div>
                    )}
                  </div>
                  {!ended && (s.join_mode === "bbb" || s.join_mode === "zoom" || s.zoom_link) ? (
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={joiningId === s.id}
                      onClick={async () => {
                        setJoinMsg("");
                        setJoiningId(s.id);
                        try {
                          if (s.join_mode === "zoom" && s.zoom_link) {
                            window.open(s.zoom_link, "_blank", "noopener,noreferrer");
                          } else {
                            await joinLiveSession(s.id);
                          }
                        } catch (e) {
                          setJoinMsg(e.response?.data?.detail || "تعذّر فتح الحصة");
                        } finally {
                          setJoiningId(null);
                        }
                      }}
                    >
                      {joiningId === s.id ? "…" : "ادخل الحصة"}
                    </button>
                  ) : !ended ? (
                    <button type="button" className="btn btn-secondary btn-sm" disabled>
                      بانتظار تفعيل اللايف
                    </button>
                  ) : null}
                </div>
              );
            })}
          </section>
        ))}
    </div>
  );
}
