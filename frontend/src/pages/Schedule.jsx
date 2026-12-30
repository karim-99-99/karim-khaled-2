import { useCallback, useEffect, useMemo, useState } from "react";
import { useAuth } from "../auth/AuthContext";
import TrialActivateBanner from "../components/TrialActivateBanner";
import client from "../api/client";
import { resolveSubjectKey } from "../theme/subjects";
import { joinLiveSession } from "../utils/joinLiveSession";
import {
  effectiveSessionStatus,
  formatSessionWhen,
  sessionDisplayTitle,
  sessionJoinUi,
} from "../utils/sessionDate";
import { formatDay } from "../utils/displayFormat";

const DAY_NAMES = ["السبت", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"];

function teacherJoinSoon(startTime) {
  if (!startTime) return false;
  const start = new Date(startTime).getTime();
  if (Number.isNaN(start)) return false;
  const now = Date.now();
  const sameDay = riyadhKey(startTime) === riyadhKey(new Date());
  return sameDay && now >= start - 30 * 60 * 1000 && now <= start + 3 * 60 * 60 * 1000;
}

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
  const { user } = useAuth();
  const [sessions, setSessions] = useState([]);
  const [week, setWeek] = useState(() => saturdayOfKey(riyadhKey(new Date())));
  const [loading, setLoading] = useState(true);
  const [joinMsg, setJoinMsg] = useState("");
  const [joiningId, setJoiningId] = useState(null);
  const [tick, setTick] = useState(0);
  const cacheKey = `zad_sessions_cache_v1_${user?.id || "anon"}`;
  const joinRole = user?.is_teacher || user?.role === "teacher" ? "teacher" : "student";

  const load = useCallback(() => {
    let hadCache = false;
    try {
      // Drop legacy unscoped cache that could leak another account's timetable.
      sessionStorage.removeItem("zad_sessions_cache_v1");
      const raw = sessionStorage.getItem(cacheKey);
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
          sessionStorage.setItem(cacheKey, JSON.stringify(list));
        } catch {
          /* ignore */
        }
      })
      .catch(() => {
        if (!hadCache) setSessions([]);
      })
      .finally(() => setLoading(false));
  }, [cacheKey]);

  useEffect(() => {
    load();
  }, [load]);

  // Refresh join gates (teacher entered / 10-minute window) without a full reload.
  useEffect(() => {
    const timer = window.setInterval(() => {
      setTick((n) => n + 1);
      load();
    }, 30000);
    return () => window.clearInterval(timer);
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
      <TrialActivateBanner />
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
        <div className="sched-weeks" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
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
        {formatDay(isoDate(week))} — {formatDay(isoDate(addDays(week, 6)))} · توقيت السعودية
      </p>

      {joinMsg && <div className="banner" style={{ marginBottom: 12 }}>{joinMsg}</div>}
      {loading && <p style={{ color: "var(--text-muted)" }}>جاري التحميل…</p>}

      {!loading &&
        days.map((day) => (
          <section
            key={day.key}
            className={day.sessions.length === 0 ? "sched-empty" : undefined}
            style={{ marginBottom: 18 }}
          >
            <h2 style={{ fontSize: 18, margin: "0 0 8px" }}>
              {day.label}
              <span style={{ color: "var(--text-muted)", fontWeight: 500, marginInlineStart: 8 }}>
                {day.sessions.length === 0
                  ? "إجازة"
                  : day.sessions.length === 1
                    ? "حصة واحدة"
                    : day.sessions.length === 2
                      ? "حصتان"
                      : day.sessions.length >= 3 && day.sessions.length <= 10
                        ? `${day.sessions.length} حصص`
                        : `${day.sessions.length} حصة`}
              </span>
            </h2>
            {day.sessions.map((s) => {
              void tick;
              const when = formatSessionWhen(s.start_time);
              const subjectKey = resolveSubjectKey(s);
              const status = effectiveSessionStatus(s);
              const lessonTitle = sessionDisplayTitle(s);
              const ended = status === "done";
              const joinUi = sessionJoinUi(s, { role: joinRole });
              const hasLive =
                !ended && (s.join_mode === "bbb" || s.join_mode === "zoom" || s.zoom_link);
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
                  <div className="session-card__body" style={{ flex: 1, minWidth: 0 }}>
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
                    ) : teacherJoinSoon(s.start_time) ? (
                      <div style={{ marginTop: 8 }}>
                        <span className="badge" style={{ opacity: 0.75 }}>المدرس لم يدخل الحصة بعد</span>
                      </div>
                    ) : null}
                  </div>
                  {hasLive && joinUi.canJoin ? (
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={joiningId === s.id}
                      onClick={async () => {
                        setJoinMsg("");
                        setJoiningId(s.id);
                        try {
                          // Always go through /join/ so time + teacher gates apply (no Zoom bypass).
                          await joinLiveSession(s.id);
                        } catch (e) {
                          setJoinMsg(e.response?.data?.detail || "تعذّر فتح الحصة");
                        } finally {
                          setJoiningId(null);
                        }
                      }}
                    >
                      {joiningId === s.id ? "…" : "ادخل الحصة"}
                    </button>
                  ) : hasLive ? (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled
                      title={joinUi.hint || undefined}
                    >
                      {joinUi.hint || "ادخل الحصة"}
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
