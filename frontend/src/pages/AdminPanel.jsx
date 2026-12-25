import { useEffect, useState } from "react";
import client, { warmApi } from "../api/client";
import { resolveSubjectKey } from "../theme/subjects";
import {
  egyptClockHintFromRiyadhLocal,
  formatSessionWhen,
  sessionDisplayTitle,
  effectiveSessionStatus,
  riyadhDatetimeLocalToIso,
  toDatetimeLocalValue,
} from "../utils/sessionDate";

function contactLabel(account) {
  return account.email || "—";
}

const TRIAL_EXCEPTION_OPTIONS = [
  { id: "custom_dates", label: "أقساط بتواريخ مختلفة" },
  { id: "full_cash", label: "سداد كامل 990" },
  { id: "one_class", label: "حصة واحدة" },
  { id: "one_subject", label: "مادة واحدة" },
  { id: "two_subjects", label: "مادتين" },
  { id: "private", label: "درس خصوصي" },
  { id: "other", label: "أخرى" },
];

function localIsoDate(d = new Date()) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function addDaysIso(iso, days) {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + days);
  return localIsoDate(d);
}

function TrialActivateFields({
  days,
  setDays,
  startDate,
  setStartDate,
  endDate,
  setEndDate,
  hasNotes,
  setHasNotes,
  exceptionKind,
  setExceptionKind,
  notes,
  setNotes,
}) {
  function applyPreset(nextDays) {
    const n = Number(nextDays) || 7;
    setDays(n);
    const start = startDate || localIsoDate();
    if (!startDate) setStartDate(start);
    setEndDate(addDaysIso(start, n - 1));
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 200 }}>
      <select
        className="form-control"
        value={String(days)}
        onChange={(e) => applyPreset(e.target.value)}
      >
        <option value={7}>تجربة 7 أيام</option>
        <option value={10}>تجربة 10 أيام</option>
      </select>
      <label style={{ fontSize: 12, color: "var(--text-muted)" }}>بداية الأسبوع المجاني</label>
      <input
        type="date"
        className="form-control"
        value={startDate}
        onChange={(e) => {
          const start = e.target.value;
          setStartDate(start);
          if (start) setEndDate(addDaysIso(start, (Number(days) || 7) - 1));
        }}
      />
      <label style={{ fontSize: 12, color: "var(--text-muted)" }}>نهاية الأسبوع المجاني</label>
      <input
        type="date"
        className="form-control"
        value={endDate}
        onChange={(e) => setEndDate(e.target.value)}
      />
      <label style={{ display: "flex", gap: 6, alignItems: "center", fontSize: 12 }}>
        <input
          type="checkbox"
          checked={hasNotes}
          onChange={(e) => {
            setHasNotes(e.target.checked);
            if (!e.target.checked) setExceptionKind("");
          }}
        />
        توجد ملاحظات (مانوال)
      </label>
      {hasNotes ? (
        <>
          <select
            className="form-control"
            value={exceptionKind}
            onChange={(e) => setExceptionKind(e.target.value)}
          >
            <option value="">نوع الاستثناء…</option>
            {TRIAL_EXCEPTION_OPTIONS.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
          </select>
          <textarea
            className="form-control"
            rows={2}
            placeholder="ملاحظات الأدمن (اختياري)"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </>
      ) : (
        <small style={{ color: "var(--text-muted)" }}>
          لا ملاحظات → أقساط شبه أوتوماتيك بعد التجربة ثم 1 مارس ثم 1 أبريل
        </small>
      )}
    </div>
  );
}

function MarketingSeatsCard() {
  const [seats, setSeats] = useState(7);
  const [gtmId, setGtmId] = useState("");
  const [msg, setMsg] = useState("");
  useEffect(() => {
    client
      .get("/admin/marketing-seats/")
      .then((res) => {
        setSeats(Number(res.data.seats_left));
        setGtmId(res.data.gtm_container_id || "");
      })
      .catch(() => {});
  }, []);
  async function saveSeats() {
    setMsg("");
    try {
      const { data } = await client.patch("/admin/marketing-seats/", { seats_left: seats });
      setSeats(Number(data.seats_left));
      setMsg("تم حفظ عدد المقاعد");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر الحفظ");
    }
  }
  async function saveGtm() {
    setMsg("");
    try {
      const { data } = await client.patch("/admin/marketing-seats/", {
        gtm_container_id: gtmId.trim(),
      });
      setGtmId(data.gtm_container_id || "");
      setMsg(
        data.gtm_container_id
          ? "تم حفظ معرّف Google Tag Manager — أضف البيكسل من داخل GTM"
          : "تم إيقاف GTM (الحقل فارغ)"
      );
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر حفظ GTM");
    }
  }
  return (
    <div className="card" style={{ padding: 16, marginBottom: 16 }}>
      <b>المقاعد المتبقية في صفحة الهبوط</b>
      <p style={{ color: "var(--text-muted)", margin: "6px 0 10px", fontSize: 14 }}>
        رقم تسويقي من 0 إلى 10 يظهر في «تبقى ن من 10».
      </p>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <input
          className="form-control"
          type="number"
          min={0}
          max={10}
          value={seats}
          onChange={(e) => setSeats(e.target.value)}
          style={{ width: 80 }}
        />
        <button type="button" className="btn btn-primary btn-sm" onClick={saveSeats}>
          حفظ المقاعد
        </button>
      </div>

      <b style={{ display: "block", marginTop: 18 }}>Google Tag Manager (بيكسل الإعلانات)</b>
      <p style={{ color: "var(--text-muted)", margin: "6px 0 10px", fontSize: 14 }}>
        ضع معرّف الحاوية مثل <span dir="ltr">GTM-XXXXXXX</span> ثم أضف بيكسل Meta / TikTok /
        Google Ads من داخل Google Tag Manager — بدون تعديل كود الموقع.
      </p>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <input
          className="form-control"
          dir="ltr"
          placeholder="GTM-PW3P48M8"
          value={gtmId}
          onChange={(e) => setGtmId(e.target.value)}
          style={{ minWidth: 200, maxWidth: 280 }}
        />
        <button type="button" className="btn btn-primary btn-sm" onClick={saveGtm}>
          حفظ GTM
        </button>
      </div>
      {msg ? <p style={{ marginTop: 10 }}>{msg}</p> : null}
    </div>
  );
}

export default function AdminPanel() {
  const [tab, setTab] = useState("accounts");
  return (
    <div>
      <h1 style={{ fontSize: 28, marginBottom: 20 }}>لوحة المدير</h1>
      <MarketingSeatsCard />
      <div className="filter-row">
        {[
          ["accounts", "كل الحسابات"],
          ["groups", "المجموعات"],
          ["schedule", "جدول الحصص"],
          ["unlocks", "فتح دروس"],
          ["parent-reports", "تقارير الأولياء"],
          ["subs", "الاشتراكات"],
          ["payments", "المدفوعات"],
        ].map(([v, t]) => (
          <span key={v} className={`chip ${tab === v ? "active" : ""}`} onClick={() => setTab(v)}>{t}</span>
        ))}
      </div>
      {tab === "accounts" && <AccountsTab />}
      {tab === "groups" && <GroupsTab />}
      {tab === "schedule" && <ScheduleTab />}
      {tab === "unlocks" && <LessonUnlockTab />}
      {tab === "parent-reports" && <ParentReportsTab />}
      {tab === "subs" && <SubsTab />}
      {tab === "payments" && <PaymentsTab />}
    </div>
  );
}

function LessonUnlockTab() {
  const [students, setStudents] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [lessons, setLessons] = useState([]);
  const [rows, setRows] = useState([]);
  const [studentId, setStudentId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [lessonId, setLessonId] = useState("");
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  function loadRows(sid) {
    const params = sid ? { student_id: sid } : {};
    return client
      .get("/admin/lesson-unlocks/", { params })
      .then((res) => setRows(res.data.results || []))
      .catch(() => setRows([]));
  }

  useEffect(() => {
    client.get("/admin/accounts/").then((res) => {
      setStudents(res.data.students || []);
    }).catch(() => setStudents([]));
    client.get("/subjects/").then((res) => {
      setSubjects(res.data.results || res.data || []);
    }).catch(() => setSubjects([]));
    loadRows("");
  }, []);

  useEffect(() => {
    if (!subjectId) {
      setLessons([]);
      setLessonId("");
      return;
    }
    client
      .get(`/subjects/${subjectId}/lessons/`)
      .then((res) => setLessons(res.data || []))
      .catch(() => setLessons([]));
  }, [subjectId]);

  async function grant() {
    setMsg("");
    if (!studentId || !lessonId) {
      setMsg("اختر الطالب والدرس");
      return;
    }
    setBusy(true);
    try {
      await client.post("/admin/lesson-unlocks/", {
        student_id: Number(studentId),
        lesson_id: Number(lessonId),
        note: note.trim(),
      });
      setMsg("تم فتح الدرس للطالب");
      setNote("");
      await loadRows(studentId);
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر فتح الدرس");
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id) {
    if (!window.confirm("إلغاء فتح هذا الدرس؟")) return;
    setBusy(true);
    try {
      await client.delete("/admin/lesson-unlocks/", { data: { id } });
      await loadRows(studentId);
      setMsg("تم الإلغاء");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر الإلغاء");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="banner" style={{ marginBottom: 16 }}>
        فتح يدوي لدرس تأسيس لطالب ذهبي قبل موعد حصته في الجدول (تجاوز قفل الجدول فقط).
      </div>
      {msg && <div className="banner" style={{ marginBottom: 12 }}>{msg}</div>}
      <div className="card" style={{ padding: 20, marginBottom: 20, display: "grid", gap: 12, maxWidth: 560 }}>
        <div className="form-group">
          <label>الطالب</label>
          <select className="form-control" value={studentId} onChange={(e) => {
            setStudentId(e.target.value);
            loadRows(e.target.value);
          }}>
            <option value="">اختر…</option>
            {students.map((s) => (
              <option key={s.id} value={s.id}>{s.full_name} — {s.email}</option>
            ))}
          </select>
        </div>
        <div className="form-group">
          <label>المادة</label>
          <select className="form-control" value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
            <option value="">اختر…</option>
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </div>
        <div className="form-group">
          <label>الدرس</label>
          <select className="form-control" value={lessonId} onChange={(e) => setLessonId(e.target.value)}>
            <option value="">اختر…</option>
            {lessons.map((l) => (
              <option key={l.id} value={l.id}>{l.order_number}. {l.title}</option>
            ))}
          </select>
        </div>
        <div className="form-group">
          <label>ملاحظة (اختياري)</label>
          <input className="form-control" value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={grant}>
          فتح الدرس للطالب
        </button>
      </div>
      <div className="section-title">الفتحات اليدوية ({rows.length})</div>
      <table className="table">
        <thead>
          <tr>
            <th>الطالب</th>
            <th>المادة</th>
            <th>الدرس</th>
            <th>بواسطة</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.student_name}</td>
              <td>{r.subject_name}</td>
              <td>{r.lesson_title}</td>
              <td>{r.unlocked_by || "—"}</td>
              <td>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => revoke(r.id)}>إلغاء</button>
              </td>
            </tr>
          ))}
          {!rows.length && (
            <tr><td colSpan={5} style={{ color: "var(--text-muted)" }}>لا فتحات يدوية بعد.</td></tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function ParentReportsTab() {
  const [q, setQ] = useState("");
  const [students, setStudents] = useState([]);
  const [selected, setSelected] = useState(null);
  const [reports, setReports] = useState(null);
  const [linkInfo, setLinkInfo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    client
      .get("/admin/accounts/")
      .then((res) => setStudents(res.data.students || []))
      .catch(() => setStudents([]));
  }, []);

  const filtered = students.filter((s) => {
    const term = q.trim().toLowerCase();
    if (!term) return true;
    return (
      (s.full_name || "").toLowerCase().includes(term) ||
      (s.phone || "").includes(term) ||
      (s.email || "").toLowerCase().includes(term) ||
      String(s.id) === term
    );
  }).slice(0, 40);

  async function openStudent(s) {
    setSelected(s);
    setBusy(true);
    setMsg("");
    try {
      const [rep, link] = await Promise.all([
        client.get(`/teacher/students/${s.id}/reports/`),
        client.get(`/admin/students/${s.id}/parent-link/`),
      ]);
      setReports(rep.data);
      setLinkInfo(link.data);
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر التحميل");
      setReports(null);
      setLinkInfo(null);
    } finally {
      setBusy(false);
    }
  }

  async function unlink(linkId) {
    if (!selected || !confirm("فك ربط ولي الأمر هذا؟")) return;
    setBusy(true);
    try {
      await client.delete(
        `/admin/students/${selected.id}/parent-link/?link_id=${linkId}`,
      );
      const { data } = await client.get(`/admin/students/${selected.id}/parent-link/`);
      setLinkInfo(data);
      setMsg("تم فك الربط");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر فك الربط");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(240px,320px) 1fr", gap: 16, alignItems: "start" }}>
      <div className="card" style={{ padding: 14 }}>
        <h2 style={{ fontSize: 18, marginTop: 0 }}>بحث بالطالب</h2>
        <input
          className="form-control"
          placeholder="اسم / جوال / رقم"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          style={{ marginBottom: 12 }}
        />
        <div style={{ maxHeight: 520, overflowY: "auto" }}>
          {filtered.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => openStudent(s)}
              style={{
                display: "block",
                width: "100%",
                textAlign: "right",
                border: 0,
                background: selected?.id === s.id ? "var(--primary-light, #eef4ff)" : "transparent",
                padding: "10px 8px",
                borderRadius: 10,
                cursor: "pointer",
                marginBottom: 4,
              }}
            >
              <strong>{s.full_name || "—"}</strong>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                #{s.id}
                {s.parent_telegram?.linked
                  ? ` · مربوط (${s.parent_telegram.linked_count})`
                  : " · غير مربوط"}
              </div>
            </button>
          ))}
          {!filtered.length && (
            <p style={{ color: "var(--text-muted)" }}>لا نتائج</p>
          )}
        </div>
      </div>

      <div>
        {!selected && (
          <p style={{ color: "var(--text-muted)" }}>اختر طالباً لعرض تايم لاين تقارير أولياء الأمور.</p>
        )}
        {msg && <div className="banner" style={{ marginBottom: 12 }}>{msg}</div>}
        {busy && <div className="spinner">جاري التحميل…</div>}
        {selected && !busy && (
          <>
            <h2 style={{ fontSize: 22, marginTop: 0 }}>
              تقارير {reports?.student?.full_name || selected.full_name}
            </h2>
            {linkInfo && (
              <div className="card" style={{ padding: 14, marginBottom: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                  <div>
                    <div style={{ fontSize: 12, color: "var(--text-muted)" }}>كود الربط</div>
                    <code>{linkInfo.code}</code>
                    {linkInfo.url ? (
                      <div style={{ fontSize: 13, marginTop: 6, wordBreak: "break-all" }}>{linkInfo.url}</div>
                    ) : null}
                  </div>
                </div>
                {(linkInfo.links || []).length === 0 && (
                  <p style={{ color: "var(--text-muted)", marginBottom: 0, marginTop: 10 }}>لا أولياء مربوطين</p>
                )}
                {(linkInfo.links || []).map((p) => (
                  <div
                    key={p.id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      gap: 8,
                      alignItems: "center",
                      marginTop: 10,
                      flexWrap: "wrap",
                    }}
                  >
                    <span>
                      {p.display_name || p.username || p.chat_id}
                      {!p.is_active ? " (موقوف)" : ""}
                    </span>
                    {p.is_active && (
                      <button type="button" className="btn btn-sm btn-ghost" onClick={() => unlink(p.id)}>
                        فك الربط
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
            {(reports?.reports || []).length === 0 && (
              <p style={{ color: "var(--text-muted)" }}>لا تقارير بعد.</p>
            )}
            <div style={{ display: "grid", gap: 12 }}>
              {(reports?.reports || []).map((r) => (
                <div key={r.id} className="card" style={{ padding: 14 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                    <strong>
                      {r.report_type === "reminder" ? "تذكير مهام" : "تقرير حصة"}
                      {r.subject_name ? ` · ${r.subject_name}` : ""}
                    </strong>
                    <span
                      className={`badge ${
                        r.status === "sent"
                          ? "badge-active"
                          : r.status === "no_parent"
                            ? "badge-expired"
                            : "badge-expired"
                      }`}
                    >
                      {r.status}
                    </span>
                  </div>
                  <div style={{ color: "var(--text-muted)", fontSize: 13, margin: "6px 0 10px" }}>
                    {r.sent_at || r.created_at}
                    {r.created_by_name ? ` · ${r.created_by_name}` : ""}
                  </div>
                  <pre
                    style={{
                      whiteSpace: "pre-wrap",
                      fontFamily: "inherit",
                      margin: 0,
                      background: "#f8fafc",
                      padding: 12,
                      borderRadius: 12,
                    }}
                  >
                    {r.content_text}
                  </pre>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function AccountsTab() {
  const [data, setData] = useState(null);
  const [subjects, setSubjects] = useState([]);
  const [view, setView] = useState("pending");
  const [q, setQ] = useState("");
  const [regionFilter, setRegionFilter] = useState("");
  const [schoolTypeFilter, setSchoolTypeFilter] = useState("");
  const [payFilter, setPayFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [trialFor, setTrialFor] = useState(null);
  const [billingFor, setBillingFor] = useState(null);

  function load(silent = false) {
    let hadAccounts = false;
    try {
      const raw = sessionStorage.getItem("zad_admin_accounts_v1");
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.students)) {
          setData(parsed);
          hadAccounts = true;
          setLoading(false);
        }
      }
    } catch {
      /* ignore */
    }
    if (!silent && !hadAccounts) setLoading(true);
    setError("");
    warmApi();
    let subjectsP;
    try {
      const raw = sessionStorage.getItem("zad_subjects_cache_v1");
      if (raw) {
        const list = JSON.parse(raw);
        if (Array.isArray(list) && list.length) {
          setSubjects(list);
          subjectsP = Promise.resolve(null);
        }
      }
    } catch {
      /* ignore */
    }
    if (!subjectsP) {
      subjectsP = client.get("/subjects/").then((subjectsRes) => {
        const list = subjectsRes.data.results || subjectsRes.data || [];
        setSubjects(list);
        try {
          sessionStorage.setItem("zad_subjects_cache_v1", JSON.stringify(list));
        } catch {
          /* ignore */
        }
      });
    }
    Promise.all([client.get("/admin/accounts/"), subjectsP])
      .then(([accountsRes]) => {
        setData(accountsRes.data);
        try {
          sessionStorage.setItem("zad_admin_accounts_v1", JSON.stringify(accountsRes.data));
        } catch {
          /* ignore */
        }
      })
      .catch((e) => {
        setError(
          e.response?.data?.detail ||
            e.message ||
            "تعذّر تحميل الحسابات — تحقق من اتصال الخادم",
        );
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  function patchStudent(userId, patch) {
    setData((d) => {
      if (!d) return d;
      return {
        ...d,
        students: d.students.map((s) => (s.id === userId ? { ...s, ...patch } : s)),
      };
    });
  }

  function patchTeacher(userId, patch) {
    setData((d) => {
      if (!d) return d;
      return {
        ...d,
        teachers: d.teachers.map((t) => (t.id === userId ? { ...t, ...patch } : t)),
      };
    });
  }

  function removeAccount(userId, role) {
    setData((d) => {
      if (!d) return d;
      if (role === "teacher") {
        return {
          ...d,
          teachers: d.teachers.filter((t) => t.id !== userId),
          totals: { ...d.totals, teachers: Math.max(0, (d.totals.teachers || 1) - 1) },
        };
      }
      return {
        ...d,
        students: d.students.filter((s) => s.id !== userId),
        totals: { ...d.totals, students: Math.max(0, (d.totals.students || 1) - 1) },
      };
    });
  }

  async function toggleActive(userId, current, label = "") {
    const next = !current;
    if (current && !next) {
      const ok = window.confirm(
        `إيقاف حساب «${label || userId}» سيمنع دخوله للمنصة كلها (كل الصفحات والمجموعات)، وليس هذه القائمة فقط.\n\nهل تريد إيقاف الحساب بالكامل؟`,
      );
      if (!ok) return;
    }
    try {
      const body = { is_active: next };
      if (current && !next) body.confirm_platform_deactivate = true;
      await client.patch(`/admin/users/${userId}/set-active/`, body);
      patchStudent(userId, { is_active: next });
      patchTeacher(userId, { is_active: next });
    } catch (e) {
      window.alert(e.response?.data?.detail || "تعذّر تحديث الحالة");
    }
  }

  async function grantSubscription(userId) {
    const daysRaw = window.prompt(
      "مدة تفعيل الاشتراك بالأيام (مثال: 30 أو 90 أو 180 أو 365):",
      "30"
    );
    if (daysRaw === null) return;
    const days = Number(daysRaw);
    if (!Number.isFinite(days) || days <= 0) {
      window.alert("أدخل عدداً صحيحاً من الأيام أكبر من صفر");
      return;
    }
    try {
      const { data: res } = await client.post(`/admin/users/${userId}/grant-subscription/`, { days });
      const sub = res?.subscription;
      patchStudent(userId, {
        is_active: true,
        subscription: {
          subscription_status: "active",
          subscription_plan: sub?.plan ?? null,
          subscription_plan_label: sub?.plan ?? null,
          subscription_start: sub?.start_date ?? null,
          subscription_end: sub?.end_date ?? null,
          subscription_days_remaining: sub?.days_remaining ?? days,
        },
      });
    } catch (e) {
      window.alert(e.response?.data?.detail || "تعذّر منح الاشتراك");
    }
  }

  async function cancelTrial(userId, fullName) {
    const label = fullName || `#${userId}`;
    if (!window.confirm(`إلغاء تفعيل الأسبوع المجاني لحساب «${label}»؟`)) return;
    try {
      const { data: res } = await client.post(`/admin/users/${userId}/cancel-trial/`);
      patchStudent(userId, {
        billing: res?.billing || null,
        has_active_subscription: false,
        is_gold: false,
        subscription_status: "none",
        subscription_end: null,
      });
      load(true);
    } catch (e) {
      window.alert(e.response?.data?.detail || "تعذّر إلغاء التجربة");
    }
  }

  async function activateTrial(userId, payload) {
    const { data: res } = await client.post(`/admin/users/${userId}/activate-trial/`, payload);
    const sub = res?.subscription;
    patchStudent(userId, {
      is_active: true,
      billing: res?.billing || null,
      subscription: {
        subscription_status: "active",
        subscription_plan: sub?.plan ?? "gold",
        subscription_plan_label: sub?.plan ?? "gold",
        subscription_start: sub?.start_date ?? null,
        subscription_end: sub?.end_date ?? null,
        subscription_days_remaining: sub?.days_remaining ?? payload.days,
      },
    });
    return res;
  }

  async function deleteAccount(user) {
    const label = user.full_name || user.email || `#${user.id}`;
    const ok = window.confirm(
      `هل تريد حذف حساب «${label}» نهائياً؟ لا يمكن التراجع عن هذا الإجراء.`
    );
    if (!ok) return;
    try {
      await client.delete(`/admin/users/${user.id}/delete/`);
      removeAccount(user.id, user.role);
    } catch (e) {
      window.alert(e.response?.data?.detail || "تعذّر حذف الحساب");
    }
  }

  async function resetPassword(user) {
    const password = window.prompt(
      `عيّن كلمة مرور جديدة لـ ${user.full_name || user.email} (6 أحرف على الأقل):`,
      ""
    );
    if (password === null) return;
    if (password.trim().length < 6) {
      window.alert("كلمة المرور يجب أن تكون 6 أحرف على الأقل");
      return;
    }
    try {
      await client.post(`/admin/users/${user.id}/set-password/`, {
        password: password.trim(),
      });
      window.alert("تم تعيين كلمة المرور. احفظها وأرسلها للطالب الآن — لن تظهر مرة أخرى من قاعدة البيانات.");
      patchStudent(user.id, { has_usable_password: true });
      patchTeacher(user.id, { has_usable_password: true });
    } catch (e) {
      window.alert(e.response?.data?.detail || "تعذّر تعيين كلمة المرور");
    }
  }

  async function changeTeacherSubject(teacherId, subjectId, subjectRole) {
    if (!subjectId) return;
    const role =
      subjectRole ||
      data?.teachers?.find((t) => t.id === teacherId)?.subject_role ||
      "main";
    try {
      const { data: res } = await client.patch(`/admin/users/${teacherId}/set-subject/`, {
        taught_subject: Number(subjectId),
        subject_role: role,
      });
      const subj = subjects.find((s) => Number(s.id) === Number(subjectId));
      patchTeacher(teacherId, {
        subject_id: Number(subjectId),
        subject_name: res?.subject_name || res?.taught_subject_name || subj?.name,
        subject_role: res?.subject_role || role,
      });
      if (Array.isArray(res?.subjects_missing_main)) {
        setData((d) => (d ? { ...d, subjects_missing_main: res.subjects_missing_main } : d));
      } else {
        load(true);
      }
    } catch (e) {
      window.alert(e.response?.data?.detail || "تعذّر تغيير المادة / الدور");
    }
  }

  if (loading && !data) {
    return (
      <div className="card" style={{ padding: 24, textAlign: "center" }}>
        <div className="spinner">جاري تحميل الحسابات…</div>
        <p style={{ color: "var(--text-muted)", marginTop: 12, fontSize: 13 }}>
          إذا استغرق الأمر طويلاً، قد يكون الخادم في وضع الإسبات — انتظر قليلاً أو حدّث الصفحة.
        </p>
      </div>
    );
  }

  if (error && !data) {
    return (
      <div className="card" style={{ padding: 24, textAlign: "center" }}>
        <div className="banner" style={{ marginBottom: 16 }}>{error}</div>
        <button type="button" className="btn btn-primary" onClick={load}>
          إعادة المحاولة
        </button>
      </div>
    );
  }

  if (!data) return null;

  const term = q.trim().toLowerCase();
  const filterFn = (p) => {
    if (
      term &&
      !(p.full_name || "").toLowerCase().includes(term) &&
      !(p.phone || "").toLowerCase().includes(term) &&
      !(p.email || "").toLowerCase().includes(term) &&
      !(p.school_name || "").toLowerCase().includes(term)
    ) {
      return false;
    }
    if (regionFilter && (p.region || "") !== regionFilter) return false;
    if (schoolTypeFilter && (p.school_type || "") !== schoolTypeFilter) return false;
    if (payFilter === "paid" && !p.billing?.payment_summary?.paid) return false;
    if (payFilter === "unpaid" && p.billing?.payment_summary?.paid) return false;
    if (payFilter === "full" && p.billing?.payment_summary?.kind !== "full") return false;
    if (payFilter === "installment" && p.billing?.payment_summary?.kind !== "installments") return false;
    return true;
  };
  const students = data.students.filter(filterFn);
  const regionOptions = [
    ...new Set(data.students.map((s) => s.region).filter(Boolean)),
  ].sort();
  const teachers = data.teachers.filter(filterFn);
  // "Pending activation": student accounts that have not been activated yet
  // (no active subscription). Admin either grants a subscription or converts
  // them to a teacher. Newest signups first so admins can spot them quickly.
  const isPending = (p) =>
    p.role === "student" && p.subscription?.subscription_status !== "active";
  const pending = data.students
    .filter(isPending)
    .filter(filterFn)
    .slice()
    .sort((a, b) => {
      const ar = a.billing?.trial_requested ? 1 : 0;
      const br = b.billing?.trial_requested ? 1 : 0;
      if (br !== ar) return br - ar;
      return String(b.created_at || "").localeCompare(String(a.created_at || ""));
    });

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
        <div className="filter-row" style={{ margin: 0 }}>
          <span className={`chip ${view === "pending" ? "active" : ""}`} onClick={() => setView("pending")}>
            قيد التفعيل ({data.students.filter(isPending).length})
          </span>
          <span className={`chip ${view === "students" ? "active" : ""}`} onClick={() => setView("students")}>
            الطلبة ({data.totals.students})
          </span>
          <span className={`chip ${view === "teachers" ? "active" : ""}`} onClick={() => setView("teachers")}>
            المدرسون ({data.totals.teachers})
          </span>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <input
            className="form-control"
            style={{ maxWidth: 220 }}
            placeholder="بحث بالاسم / الجوال / المدرسة"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <select
            className="form-control"
            style={{ maxWidth: 160 }}
            value={regionFilter}
            onChange={(e) => setRegionFilter(e.target.value)}
          >
            <option value="">كل المناطق</option>
            {regionOptions.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
          <select
            className="form-control"
            style={{ maxWidth: 150 }}
            value={schoolTypeFilter}
            onChange={(e) => setSchoolTypeFilter(e.target.value)}
          >
            <option value="">كل المدارس</option>
            <option value="government">حكومية</option>
            <option value="private">أهلية</option>
          </select>
          <select
            className="form-control"
            style={{ maxWidth: 170 }}
            value={payFilter}
            onChange={(e) => setPayFilter(e.target.value)}
          >
            <option value="all">كل حالات الدفع</option>
            <option value="paid">دفعوا</option>
            <option value="unpaid">لم يدفعوا</option>
            <option value="full">سداد كامل</option>
            <option value="installment">دفعوا قسط</option>
          </select>
        </div>
      </div>

      {view === "pending" && (
        <div className="card" style={{ padding: 12, overflowX: "auto" }}>
          {pending.length === 0 ? (
            <div style={{ padding: 24, textAlign: "center", color: "var(--text-muted)" }}>
              لا توجد حسابات في انتظار التفعيل.
            </div>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>الاسم</th>
                  <th>التواصل</th>
                  <th>التليفون</th>
                  <th>تاريخ التسجيل</th>
                  <th>الدور</th>
                  <th>المادة (للمدرس)</th>
                  <th>التجربة / مسار الدفع</th>
                  <th>الإجراء</th>
                </tr>
              </thead>
              <tbody>
                {pending.map((p) => (
                  <PendingRow key={p.id} account={p} subjects={subjects} onDone={() => load(true)} />
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {view === "students" && (
        <div className="card" style={{ padding: 12, overflowX: "auto" }}>
          {(data.gold_without_group || []).length > 0 && (
            <div className="banner" style={{ marginBottom: 12 }}>
              مشتركون ذهبيون بلا مجموعة ({data.gold_without_group.length}) — لن يحضروا
              الحصص حتى تضيفهم لمجموعة:{" "}
              <strong>
                {(data.gold_without_group || [])
                  .map((s) => s.full_name || s.email || `#${s.id}`)
                  .join("، ")}
              </strong>
            </div>
          )}
          <table className="table">
            <thead>
              <tr>
                <th>الاسم</th>
                <th>الجوال</th>
                <th>المنطقة</th>
                <th>المدرسة</th>
                <th>النوع</th>
                <th>الاشتراك</th>
                <th>الدفع</th>
                <th>مدة الاشتراك</th>
                <th>ينتهي في</th>
                <th>المجموعات</th>
                <th>ولي الأمر (تليجرام)</th>
                <th>كلمة المرور</th>
                <th>الحساب</th>
              </tr>
            </thead>
            <tbody>
              {students.map((s) => {
                const goldNoGroup =
                  !s.groups?.length &&
                  s.subscription?.subscription_status === "active" &&
                  ["gold", "quarterly", "yearly"].includes(
                    s.subscription?.subscription_plan,
                  );
                return (
                <tr
                  key={s.id}
                  style={
                    goldNoGroup
                      ? { background: "rgba(220, 38, 38, 0.06)" }
                      : undefined
                  }
                >
                  <td>
                    <strong>{s.full_name || "—"}</strong>{" "}
                    <span style={{ color: "var(--text-muted)", fontSize: 11 }}>#{s.id}</span>
                    {goldNoGroup ? (
                      <div style={{ color: "var(--red, #dc2626)", fontSize: 12, marginTop: 2 }}>
                        ذهبي بلا مجموعة
                      </div>
                    ) : null}
                  </td>
                  <td>{s.phone || "—"}</td>
                  <td>{s.region || "—"}</td>
                  <td>
                    {s.school_name || "—"}
                    {s.city ? (
                      <div style={{ color: "var(--text-muted)", fontSize: 12 }}>{s.city}</div>
                    ) : null}
                  </td>
                  <td>
                    {s.school_type === "government"
                      ? "حكومية"
                      : s.school_type === "private"
                        ? "أهلية"
                        : "—"}
                  </td>
                  <td>
                    <span className={`badge ${s.subscription.subscription_status === "active" ? "badge-active" : "badge-expired"}`}>
                      {s.subscription.subscription_status === "active" ? "مشترك" : "غير مشترك"}
                    </span>
                  </td>
                  <td>
                    <span className={`badge ${s.billing?.payment_summary?.paid ? "badge-active" : "badge-expired"}`}>
                      {s.billing?.payment_summary?.label || "لم يدفع"}
                    </span>
                  </td>
                  <td>
                    {s.subscription.subscription_status === "active"
                      ? `${s.subscription.subscription_plan_label} (${s.subscription.subscription_days_remaining} يوم)`
                      : "—"}
                  </td>
                  <td>{s.subscription.subscription_end || "—"}</td>
                  <td>
                    {s.groups.length ? (
                      s.groups.join("، ")
                    ) : (
                      <span style={{ color: goldNoGroup ? "var(--red, #dc2626)" : "var(--text-muted)", fontWeight: goldNoGroup ? 700 : 400 }}>
                        بدون مجموعة
                      </span>
                    )}
                  </td>
                  <td style={{ fontSize: 13 }}>
                    {s.parent_telegram?.linked ? (
                      <span className="badge badge-active">
                        مربوط ({s.parent_telegram.linked_count})
                      </span>
                    ) : (
                      <span className="badge badge-expired">غير مربوط</span>
                    )}
                    {s.parent_telegram?.code ? (
                      <div style={{ color: "var(--text-muted)", marginTop: 4 }}>
                        <code>{s.parent_telegram.code}</code>
                      </div>
                    ) : null}
                  </td>
                  <td style={{ whiteSpace: "nowrap", fontSize: 13 }}>
                    {s.has_usable_password ? (
                      <span className="badge badge-active">معيّنة</span>
                    ) : (
                      <span className="badge badge-expired">بدون كلمة مرور</span>
                    )}{" "}
                    <button className="btn btn-sm btn-secondary" onClick={() => resetPassword(s)}>
                      تعيين كلمة مرور
                    </button>
                  </td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    <button className={`btn btn-sm ${s.is_active ? "btn-ghost" : "btn-primary"}`}
                      onClick={() => toggleActive(s.id, s.is_active, s.full_name)}
                      title={s.is_active ? "يوقف دخول الحساب للمنصة كلها" : "يعيد تفعيل الحساب"}>
                      {s.is_active ? "إيقاف الحساب" : "تفعيل الحساب"}
                    </button>{" "}
                    <button className="btn btn-sm btn-primary" onClick={() => setTrialFor(s.id)}>
                      {s.billing?.trial_active || s.billing?.trial_started_at
                        ? "تعديل التجربة"
                        : "تجربة مجانية"}
                    </button>{" "}
                    {s.billing?.trial_active ? (
                      <button
                        className="btn btn-sm btn-ghost"
                        style={{ color: "var(--error)" }}
                        onClick={() => cancelTrial(s.id, s.full_name)}
                      >
                        إلغاء التجربة
                      </button>
                    ) : null}{" "}
                    <button className="btn btn-sm btn-secondary" onClick={() => setBillingFor(s)}>
                      فوترة يدوية
                    </button>{" "}
                    <button className="btn btn-sm btn-secondary" onClick={() => grantSubscription(s.id)}>
                      مدة التفعيل
                    </button>{" "}
                    <button className="btn btn-sm btn-ghost" style={{ color: "var(--error)" }}
                      onClick={() => deleteAccount(s)}>
                      حذف
                    </button>
                    {s.billing?.trial_active ? (
                      <div style={{ marginTop: 6 }}>
                        <span className="badge badge-active">أسبوع مجاني ساري</span>
                      </div>
                    ) : s.billing?.trial_ended ? (
                      <div style={{ marginTop: 6 }}>
                        <span className="badge badge-expired">انتهت / ألغيت التجربة</span>
                      </div>
                    ) : null}
                    {s.billing?.exists || s.billing?.trial_active || s.billing?.trial_ends_at ? (
                      <div style={{ marginTop: 6, fontSize: 11, color: "var(--text-muted)" }}>
                        {s.billing.billing_mode_label || s.billing.billing_mode || ""}
                        {s.billing.trial_ends_at
                          ? ` · تجربة حتى ${new Date(s.billing.trial_ends_at).toLocaleDateString("ar-EG")}`
                          : ""}
                        {s.billing.content_unlock_frozen ? " · مجمّد" : ""}
                      </div>
                    ) : null}
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
          {trialFor ? (
            <TrialActivateModal
              onClose={() => setTrialFor(null)}
              onSubmit={async (payload) => {
                try {
                  await activateTrial(trialFor, payload);
                  setTrialFor(null);
                } catch (e) {
                  window.alert(e.response?.data?.detail || "تعذّر تفعيل التجربة");
                }
              }}
            />
          ) : null}
          {billingFor ? (
            <ManualBillingModal
              student={billingFor}
              onDone={(billing) => {
                if (billing) patchStudent(billingFor.id, { billing });
                setBillingFor(null);
                load(true);
              }}
            />
          ) : null}
        </div>
      )}

      {view === "teachers" && (
        <div className="card" style={{ padding: 12, overflowX: "auto" }}>
          {(data.subjects_missing_main || []).length > 0 && (
            <div className="banner" style={{ marginBottom: 12 }}>
              مواد بلا مدرس أساسي — الأدمن فقط يعدّل محتواها حتى تعيين أساسي:{" "}
              <strong>
                {(data.subjects_missing_main || []).map((s) => s.name).join("، ")}
              </strong>
            </div>
          )}
          <table className="table">
            <thead>
              <tr>
                <th>الاسم</th>
                <th>التواصل</th>
                <th>التليفون</th>
                <th>المادة</th>
                <th>الدور</th>
                <th>عدد المجموعات</th>
                <th>المجموعات</th>
                <th>كلمة المرور</th>
                <th>الحساب</th>
              </tr>
            </thead>
            <tbody>
              {teachers.map((t) => (
                <tr key={t.id}>
                  <td>
                    <strong>{t.full_name || "—"}</strong>{" "}
                    <span style={{ color: "var(--text-muted)", fontSize: 11 }}>#{t.id}</span>
                  </td>
                  <td>{contactLabel(t)}</td>
                  <td>{t.phone || "—"}</td>
                  <td>
                    <select
                      className="form-control"
                      style={{ minWidth: 140 }}
                      value={t.subject_id || ""}
                      onChange={(e) =>
                        changeTeacherSubject(t.id, e.target.value, t.subject_role || "main")
                      }
                    >
                      <option value="">غير محددة</option>
                      {subjects.map((s) => (
                        <option key={s.id} value={s.id}>{s.name}</option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <select
                      className="form-control"
                      style={{ minWidth: 120 }}
                      value={t.subject_role || "main"}
                      disabled={!t.subject_id}
                      onChange={(e) =>
                        changeTeacherSubject(t.id, t.subject_id, e.target.value)
                      }
                    >
                      <option value="main">أساسي</option>
                      <option value="secondary">ثانوي</option>
                    </select>
                  </td>
                  <td><strong>{t.groups_count}</strong></td>
                  <td>
                    {t.groups.length ? t.groups.join("، ") : <span style={{ color: "var(--text-muted)" }}>بدون مجموعة</span>}
                  </td>
                  <td style={{ whiteSpace: "nowrap", fontSize: 13 }}>
                    {t.has_usable_password ? (
                      <span className="badge badge-active">معيّنة</span>
                    ) : (
                      <span className="badge badge-expired">بدون كلمة مرور</span>
                    )}{" "}
                    <button className="btn btn-sm btn-secondary" onClick={() => resetPassword(t)}>
                      تعيين كلمة مرور
                    </button>
                  </td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    <button className={`btn btn-sm ${t.is_active ? "btn-ghost" : "btn-primary"}`}
                      onClick={() => toggleActive(t.id, t.is_active, t.full_name)}
                      title={t.is_active ? "يوقف دخول الحساب للمنصة كلها" : "يعيد تفعيل الحساب"}>
                      {t.is_active ? "إيقاف الحساب" : "تفعيل الحساب"}
                    </button>{" "}
                    <button className="btn btn-sm btn-ghost" style={{ color: "var(--error)" }}
                      onClick={() => deleteAccount(t)}>
                      حذف
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function TrialActivateModal({ onClose, onSubmit }) {
  const [days, setDays] = useState(7);
  const [startDate, setStartDate] = useState(() => localIsoDate());
  const [endDate, setEndDate] = useState(() => addDaysIso(localIsoDate(), 6));
  const [hasNotes, setHasNotes] = useState(false);
  const [exceptionKind, setExceptionKind] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    setErr("");
    if (!startDate || !endDate) {
      setErr("حدد يوم البداية ويوم النهاية");
      return;
    }
    if (endDate < startDate) {
      setErr("تاريخ النهاية قبل تاريخ البداية");
      return;
    }
    if (hasNotes && !exceptionKind) {
      setErr("اختر نوع الاستثناء");
      return;
    }
    setBusy(true);
    try {
      await onSubmit({
        days,
        start_date: startDate,
        end_date: endDate,
        has_admin_notes: hasNotes,
        exception_kind: hasNotes ? exceptionKind : "",
        admin_notes: notes,
      });
    } catch (e) {
      setErr(e.response?.data?.detail || e.message || "تعذّر التفعيل");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(15,23,42,0.45)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 50,
        padding: 16,
      }}
    >
      <div className="card" style={{ padding: 20, maxWidth: 420, width: "100%" }}>
        <h3 style={{ marginTop: 0 }}>تفعيل / تعديل التجربة المجانية</h3>
        <p style={{ color: "var(--text-muted)", fontSize: 13, marginTop: 0 }}>
          غيّر تاريخ البداية والنهاية لإطالة أو تقصير المدة، أو فعّل حساباً لم يبدأ التجربة بعد.
        </p>
        <TrialActivateFields
          days={days}
          setDays={setDays}
          startDate={startDate}
          setStartDate={setStartDate}
          endDate={endDate}
          setEndDate={setEndDate}
          hasNotes={hasNotes}
          setHasNotes={setHasNotes}
          exceptionKind={exceptionKind}
          setExceptionKind={setExceptionKind}
          notes={notes}
          setNotes={setNotes}
        />
        {err ? <div className="error-text" style={{ marginTop: 8 }}>{err}</div> : null}
        <div style={{ display: "flex", gap: 8, marginTop: 14, justifyContent: "flex-end" }}>
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={onClose}>
            إلغاء
          </button>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={submit}>
            {busy ? "…" : "تفعيل التجربة"}
          </button>
        </div>
      </div>
    </div>
  );
}

function ManualBillingModal({ student, onDone }) {
  const [tab, setTab] = useState("offer");
  const [due1, setDue1] = useState("");
  const [due2, setDue2] = useState("");
  const [due3, setDue3] = useState("");
  const [amount1, setAmount1] = useState("330");
  const [amount2, setAmount2] = useState("330");
  const [amount3, setAmount3] = useState("330");
  const [kind, setKind] = useState("full_cash");
  const [amount, setAmount] = useState("990");
  const [title, setTitle] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [openNow, setOpenNow] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [offers, setOffers] = useState(student?.billing?.offers || []);

  useEffect(() => {
    const defaults = {
      full_cash: "990",
      one_class: "50",
      one_subject: "330",
      two_subjects: "660",
      private: "150",
      other: "",
    };
    setAmount(defaults[kind] ?? "");
  }, [kind]);

  async function submitCustom() {
    setErr("");
    setMsg("");
    if (!due1 || !due2 || !due3) {
      setErr("حدد تواريخ الأقساط الثلاثة");
      return;
    }
    setBusy(true);
    try {
      const { data } = await client.post(
        `/admin/users/${student.id}/billing/custom-installments/`,
        {
          due1,
          due2,
          due3,
          amount1,
          amount2,
          amount3,
        }
      );
      setMsg("تم ضبط الأقساط المخصصة");
      if (data.billing?.offers) setOffers(data.billing.offers);
      onDone(data.billing);
    } catch (e) {
      setErr(e.response?.data?.detail || "تعذّر حفظ الأقساط");
    } finally {
      setBusy(false);
    }
  }

  async function submitOffer() {
    setErr("");
    setMsg("");
    if (kind !== "full_cash" && (!amount || Number(amount) <= 0)) {
      setErr("أدخل مبلغاً صالحاً");
      return;
    }
    setBusy(true);
    try {
      const { data } = await client.post(`/admin/users/${student.id}/billing/offers/`, {
        kind,
        amount: kind === "full_cash" ? amount || "990" : amount,
        title,
        due_date: dueDate || undefined,
        open_now: openNow,
      });
      setMsg(
        data.pay_url
          ? "تم إنشاء العرض وفتح رابط الدفع"
          : "تم إنشاء العرض (أضف مفاتيح Stripe لفتح الرابط)"
      );
      if (data.billing?.offers) setOffers(data.billing.offers);
      else if (data.offer_id) {
        setOffers((prev) => [
          {
            id: data.offer_id,
            kind,
            title: title || kind,
            amount: String(amount || "990"),
            status: "open",
            hosted_invoice_url: data.pay_url || "",
            payable: true,
          },
          ...prev,
        ]);
      }
    } catch (e) {
      setErr(e.response?.data?.detail || "تعذّر إنشاء العرض");
    } finally {
      setBusy(false);
    }
  }

  async function markPaid(offerId) {
    setBusy(true);
    setErr("");
    try {
      const { data } = await client.post(
        `/admin/users/${student.id}/billing/offers/${offerId}/mark-paid/`,
        {}
      );
      setMsg("تم تعليم العرض كمدفوع");
      if (data.billing?.offers) setOffers(data.billing.offers);
    } catch (e) {
      setErr(e.response?.data?.detail || "تعذّر التعليم كمدفوع");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(15,23,42,0.45)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 50,
        padding: 16,
      }}
    >
      <div className="card" style={{ padding: 20, maxWidth: 480, width: "100%", maxHeight: "90vh", overflow: "auto" }}>
        <h3 style={{ marginTop: 0 }}>
          فوترة يدوية — {student.full_name || `#${student.id}`}
        </h3>
        <div className="filter-row" style={{ marginBottom: 12 }}>
          <span className={`chip ${tab === "offer" ? "active" : ""}`} onClick={() => setTab("offer")}>
            عرض / سداد
          </span>
          <span className={`chip ${tab === "custom" ? "active" : ""}`} onClick={() => setTab("custom")}>
            أقساط مخصصة
          </span>
        </div>

        {tab === "custom" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <p style={{ fontSize: 13, color: "var(--text-muted)", margin: 0 }}>
              مسار C: ثلاثة تواريخ استحقاق مخصصة (مع مبالغ اختيارية).
            </p>
            {[
              [1, due1, setDue1, amount1, setAmount1],
              [2, due2, setDue2, amount2, setAmount2],
              [3, due3, setDue3, amount3, setAmount3],
            ].map(([n, due, setDue, amt, setAmt]) => (
              <div key={n} style={{ display: "flex", gap: 8 }}>
                <label style={{ flex: 1, fontSize: 12 }}>
                  قسط {n} — التاريخ
                  <input
                    type="date"
                    className="form-control"
                    value={due}
                    onChange={(e) => setDue(e.target.value)}
                  />
                </label>
                <label style={{ width: 100, fontSize: 12 }}>
                  المبلغ
                  <input
                    className="form-control"
                    value={amt}
                    onChange={(e) => setAmt(e.target.value)}
                  />
                </label>
              </div>
            ))}
            <button type="button" className="btn btn-primary" disabled={busy} onClick={submitCustom}>
              {busy ? "…" : "حفظ الأقساط"}
            </button>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <p style={{ fontSize: 13, color: "var(--text-muted)", margin: 0 }}>
              مسارات B / D–G: سداد كامل أو عرض لمرة واحدة.
            </p>
            <select className="form-control" value={kind} onChange={(e) => setKind(e.target.value)}>
              {TRIAL_EXCEPTION_OPTIONS.filter((o) => o.id !== "custom_dates").map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
            <input
              className="form-control"
              placeholder="عنوان العرض (اختياري)"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <input
              className="form-control"
              placeholder="المبلغ ر.س"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
            <input
              type="date"
              className="form-control"
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
            />
            <label style={{ display: "flex", gap: 6, alignItems: "center", fontSize: 12 }}>
              <input type="checkbox" checked={openNow} onChange={(e) => setOpenNow(e.target.checked)} />
              فتح فاتورة Stripe الآن (إن وُجدت المفاتيح)
            </label>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={submitOffer}>
              {busy ? "…" : "إنشاء العرض"}
            </button>

            {offers.length > 0 ? (
              <div style={{ marginTop: 8 }}>
                <strong style={{ fontSize: 13 }}>عروض حديثة</strong>
                <ul style={{ margin: "8px 0 0", paddingInlineStart: 18, fontSize: 13 }}>
                  {offers.slice(0, 8).map((o) => (
                    <li key={o.id} style={{ marginBottom: 6 }}>
                      {o.title || o.kind} · {o.amount} · {o.status}
                      {o.hosted_invoice_url ? (
                        <>
                          {" "}
                          <a href={o.hosted_invoice_url} target="_blank" rel="noreferrer">
                            رابط الدفع
                          </a>
                        </>
                      ) : null}
                      {o.status !== "paid" && o.status !== "void" ? (
                        <>
                          {" "}
                          <button
                            type="button"
                            className="btn btn-sm btn-ghost"
                            disabled={busy}
                            onClick={() => markPaid(o.id)}
                          >
                            تعليم مدفوع
                          </button>
                        </>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        )}

        {err ? <div className="error-text" style={{ marginTop: 8 }}>{err}</div> : null}
        {msg ? <div className="banner" style={{ marginTop: 8 }}>{msg}</div> : null}
        <div style={{ display: "flex", gap: 8, marginTop: 14, justifyContent: "flex-end" }}>
          <button
            type="button"
            className="btn btn-ghost"
            disabled={busy}
            onClick={() => onDone(null)}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

function PendingRow({ account, subjects, onDone }) {
  const [role, setRole] = useState(account.role || "student");
  const [subjectId, setSubjectId] = useState(account.subject_id || "");
  const [days, setDays] = useState(7);
  const [startDate, setStartDate] = useState(() => localIsoDate());
  const [endDate, setEndDate] = useState(() => addDaysIso(localIsoDate(), 6));
  const [hasNotes, setHasNotes] = useState(false);
  const [exceptionKind, setExceptionKind] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function activate() {
    setErr("");
    if (role === "teacher" && !subjectId) {
      setErr("اختر المادة");
      return;
    }
    if (role === "student") {
      if (!startDate || !endDate) {
        setErr("حدد يوم البداية ويوم النهاية");
        return;
      }
      if (endDate < startDate) {
        setErr("تاريخ النهاية قبل تاريخ البداية");
        return;
      }
      if (hasNotes && !exceptionKind) {
        setErr("اختر نوع الاستثناء");
        return;
      }
    }
    setBusy(true);
    try {
      await client.patch(`/admin/users/${account.id}/set-role/`, {
        role,
        taught_subject: role === "teacher" ? Number(subjectId) : null,
        subject_role: role === "teacher" ? "main" : undefined,
      });
      if (role === "student") {
        await client.post(`/admin/users/${account.id}/activate-trial/`, {
          days: Number(days) || 7,
          start_date: startDate,
          end_date: endDate,
          has_admin_notes: hasNotes,
          exception_kind: hasNotes ? exceptionKind : "",
          admin_notes: notes,
        });
      } else {
        await client.patch(`/admin/users/${account.id}/set-active/`, { is_active: true });
      }
      onDone();
    } catch (e) {
      setErr(e.response?.data?.detail || "تعذّر التفعيل");
    } finally {
      setBusy(false);
    }
  }

  async function removeAccount() {
    const label = account.full_name || account.email || `#${account.id}`;
    if (!window.confirm(`حذف حساب «${label}» نهائياً؟`)) return;
    setBusy(true);
    setErr("");
    try {
      await client.delete(`/admin/users/${account.id}/delete/`);
      onDone();
    } catch (e) {
      setErr(e.response?.data?.detail || "تعذّر الحذف");
    } finally {
      setBusy(false);
    }
  }

  return (
    <tr>
      <td>
        <strong>{account.full_name || "—"}</strong>{" "}
        <span style={{ color: "var(--text-muted)", fontSize: 11 }}>#{account.id}</span>
        {account.billing?.trial_requested ? (
          <div style={{ marginTop: 4 }}>
            <span className="badge badge-expired">طلب أسبوع مجاني</span>
          </div>
        ) : null}
      </td>
      <td>{contactLabel(account)}</td>
      <td>{account.phone || "—"}</td>
      <td style={{ whiteSpace: "nowrap", fontSize: 13 }}>
        {account.created_at
          ? new Date(account.created_at).toLocaleString("ar-EG", {
              dateStyle: "short",
              timeStyle: "short",
            })
          : "—"}
        {account.billing?.trial_requested_at ? (
          <div style={{ color: "var(--text-muted)", fontSize: 11, marginTop: 4 }}>
            طلب التجربة:{" "}
            {new Date(account.billing.trial_requested_at).toLocaleString("ar-EG", {
              dateStyle: "short",
              timeStyle: "short",
            })}
          </div>
        ) : null}
      </td>
      <td>
        <select className="form-control" style={{ minWidth: 110 }} value={role}
          onChange={(e) => setRole(e.target.value)}>
          <option value="student">طالب</option>
          <option value="teacher">مدرس</option>
        </select>
      </td>
      <td>
        {role === "teacher" ? (
          <select className="form-control" style={{ minWidth: 130 }} value={subjectId}
            onChange={(e) => setSubjectId(e.target.value)}>
            <option value="">اختر المادة</option>
            {subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        ) : (
          <span style={{ color: "var(--text-muted)" }}>—</span>
        )}
      </td>
      <td>
        {role === "student" ? (
          <TrialActivateFields
            days={days}
            setDays={setDays}
            startDate={startDate}
            setStartDate={setStartDate}
            endDate={endDate}
            setEndDate={setEndDate}
            hasNotes={hasNotes}
            setHasNotes={setHasNotes}
            exceptionKind={exceptionKind}
            setExceptionKind={setExceptionKind}
            notes={notes}
            setNotes={setNotes}
          />
        ) : (
          <span style={{ color: "var(--text-muted)" }}>—</span>
        )}
      </td>
      <td style={{ whiteSpace: "nowrap" }}>
        <button className="btn btn-sm btn-primary" disabled={busy} onClick={activate}>
          {busy ? "…" : role === "student" ? "تفعيل التجربة" : "تفعيل الحساب"}
        </button>{" "}
        <button className="btn btn-sm btn-ghost" style={{ color: "var(--error)" }} disabled={busy} onClick={removeAccount}>
          حذف
        </button>
        {err && <div className="error-text" style={{ fontSize: 11 }}>{err}</div>}
      </td>
    </tr>
  );
}

function GroupsTab() {
  const [groups, setGroups] = useState([]);
  const [groupsLoading, setGroupsLoading] = useState(true);
  const [pickersLoaded, setPickersLoaded] = useState(false);
  const [name, setName] = useState("");
  const [open, setOpen] = useState(null);
  const [students, setStudents] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [availableStudents, setAvailableStudents] = useState([]);
  const [teachers, setTeachers] = useState([]);
  const [studentId, setStudentId] = useState("");
  const [teacherId, setTeacherId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [msg, setMsg] = useState("");

  function load() {
    setGroupsLoading(true);
    client
      .get("/admin/groups/")
      .then((res) => setGroups(res.data.results || res.data || []))
      .catch(() => setGroups([]))
      .finally(() => setGroupsLoading(false));
  }
  function loadPickers(force = false) {
    if (pickersLoaded && !force) return;
    client.get("/admin/available-students/").then((res) => setAvailableStudents(res.data));
    client.get("/admin/teachers/").then((res) => setTeachers(res.data));
    setPickersLoaded(true);
  }
  useEffect(() => {
    load();
    // Subjects + pickers only when opening a group (not on every Groups tab mount).
    try {
      const raw = sessionStorage.getItem("zad_subjects_cache_v1");
      if (raw) setSubjects(JSON.parse(raw));
    } catch {
      /* ignore */
    }
  }, []);

  async function create() {
    const trimmed = (name || "").trim();
    if (!trimmed) {
      setMsg("اسم المجموعة مطلوب");
      return;
    }
    setMsg("");
    try {
      await client.post("/admin/groups/", { name: trimmed });
      setName("");
      load();
      setMsg("تم إنشاء المجموعة");
    } catch (e) {
      const err =
        e.response?.data?.name?.[0] ||
        e.response?.data?.detail ||
        "تعذّر إنشاء المجموعة";
      setMsg(err);
    }
  }

  function openGroup(g) {
    setOpen(g);
    setMsg("");
    setStudentId("");
    setTeacherId("");
    setSubjectId("");
    loadPickers();
    if (!subjects.length) {
      client.get("/subjects/").then((res) => {
        const list = res.data.results || res.data || [];
        setSubjects(list);
        try {
          sessionStorage.setItem("zad_subjects_cache_v1", JSON.stringify(list));
        } catch {
          /* ignore */
        }
      });
    }
    client.get(`/admin/groups/${g.id}/students/`).then((res) => setStudents(res.data));
  }

  async function addStudent() {
    if (!studentId) return;
    setMsg("");
    try {
      await client.post(`/admin/groups/${open.id}/students/`, { student_id: Number(studentId) });
      setStudentId("");
      openGroup(open);
      setGroups((gs) =>
        gs.map((g) =>
          g.id === open.id
            ? { ...g, student_count: (g.student_count || 0) + 1 }
            : g
        )
      );
      loadPickers(true);
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر إضافة الطالب");
    }
  }

  const selectedTeacher = teachers.find((t) => String(t.id) === String(teacherId));
  const teacherSubjectIds = new Set(
    (selectedTeacher?.account_subject_ids?.length
      ? selectedTeacher.account_subject_ids
      : selectedTeacher?.taught_subject
        ? [selectedTeacher.taught_subject]
        : []
    ).map(Number),
  );
  const teacherSubjectOptions = subjects.filter((s) => teacherSubjectIds.has(Number(s.id)));
  const teachersForSubject = subjectId
    ? teachers.filter((t) => {
        const ids = (t.account_subject_ids?.length
          ? t.account_subject_ids
          : t.taught_subject
            ? [t.taught_subject]
            : []
        ).map(Number);
        return ids.includes(Number(subjectId));
      })
    : teachers;

  function pickTeacher(nextTeacherId) {
    setTeacherId(nextTeacherId);
    const t = teachers.find((row) => String(row.id) === String(nextTeacherId));
    if (!t) return;
    const ids = (t.account_subject_ids?.length
      ? t.account_subject_ids
      : t.taught_subject
        ? [t.taught_subject]
        : []
    ).map(Number);
    if (ids.length === 1) {
      setSubjectId(String(ids[0]));
    } else if (subjectId && !ids.includes(Number(subjectId))) {
      setSubjectId(ids[0] ? String(ids[0]) : "");
    }
  }

  async function addTeacher(replaceExisting = false) {
    // Button clicks pass the event as the first argument. Only an explicit
    // true means "replace the current teacher for this subject".
    const replace = replaceExisting === true;
    if (!teacherId) {
      setMsg("اختر المدرس");
      return;
    }
    const resolvedSubject =
      subjectId ||
      (selectedTeacher?.taught_subject ? String(selectedTeacher.taught_subject) : "");
    if (!resolvedSubject) {
      setMsg("حدد مادة المدرس في حسابه أولاً");
      return;
    }
    if (teacherSubjectIds.size && !teacherSubjectIds.has(Number(resolvedSubject))) {
      setMsg("لا يمكن إضافة المدرس لمادة غير مادته");
      return;
    }
    setMsg("");
    try {
      const { data } = await client.post(`/admin/groups/${open.id}/teachers/`, {
        teacher_id: Number(teacherId),
        subject: Number(resolvedSubject),
        replace_existing: replace || undefined,
      });
      setTeacherId("");
      setSubjectId("");
      load();
      setMsg(replace ? "تم استبدال مدرس المادة" : "تمت إضافة المدرس");
      return data;
    } catch (e) {
      const body = e.response?.data || {};
      if (body.code === "subject_teacher_exists" && !replace) {
        const ok = window.confirm(
          `${body.detail || "المادة لديها مدرس بالفعل."}\n\nاستبدال المدرس الحالي بالمدرس الجديد؟`,
        );
        if (ok) {
          await addTeacher(true);
          return;
        }
      }
      setMsg(body.detail || "تعذّر إضافة المدرس");
    }
  }

  async function toggleActive(userId, current, label) {
    const next = !current;
    if (current && !next) {
      const ok = window.confirm(
        `تنبيه: زر الإيقاف هنا لا يخرج الطالب من المجموعة فقط.\n\nإيقاف حساب «${label || userId}» سيمنع دخوله للمنصة كلها (الدروس والحصص والاختبارات).\n\nهل تريد إيقاف الحساب بالكامل؟`,
      );
      if (!ok) return;
    }
    try {
      const body = { is_active: next };
      if (current && !next) body.confirm_platform_deactivate = true;
      await client.patch(`/admin/users/${userId}/set-active/`, body);
      openGroup(open);
      loadPickers(true);
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر تحديث حالة الحساب");
    }
  }

  async function renameGroup(g) {
    const next = window.prompt("اسم المجموعة الجديد:", g.name);
    if (next === null) return;
    const trimmed = next.trim();
    if (!trimmed || trimmed === g.name) return;
    setMsg("");
    try {
      await client.patch(`/admin/groups/${g.id}/`, { name: trimmed });
      if (open?.id === g.id) setOpen((o) => (o ? { ...o, name: trimmed } : o));
      load();
      setMsg("تم تعديل اسم المجموعة");
    } catch (e) {
      setMsg(
        e.response?.data?.name?.[0] ||
          e.response?.data?.detail ||
          "تعذّر تعديل الاسم",
      );
    }
  }

  async function deleteGroup(g) {
    const ok = window.confirm(
      `حذف المجموعة «${g.name}» نهائيًا؟ سيُزال الطلاب والمدرسون منها (الحسابات نفسها تبقى).`,
    );
    if (!ok) return;
    setMsg("");
    try {
      await client.delete(`/admin/groups/${g.id}/`);
      if (open?.id === g.id) {
        setOpen(null);
        setStudents([]);
      }
      load();
      loadPickers(true);
      setMsg("تم حذف المجموعة");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر حذف المجموعة");
    }
  }

  async function removeStudent(studentUserId, label) {
    const ok = window.confirm(`إزالة الطالب «${label}» من هذه المجموعة؟`);
    if (!ok) return;
    setMsg("");
    try {
      await client.delete(`/admin/groups/${open.id}/students/${studentUserId}/`);
      openGroup(open);
      load();
      loadPickers(true);
      setMsg("تمت إزالة الطالب من المجموعة");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر إزالة الطالب");
    }
  }

  async function removeTeacher(linkId, label) {
    const ok = window.confirm(`إزالة المدرس «${label}» من هذه المجموعة؟`);
    if (!ok) return;
    setMsg("");
    try {
      await client.delete(`/admin/groups/${open.id}/teachers/${linkId}/`);
      openGroup(open);
      load();
      setMsg("تمت إزالة المدرس من المجموعة");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر إزالة المدرس");
    }
  }

  async function moveStudent(studentUserId, label) {
    const others = groups.filter((g) => g.id !== open.id);
    if (!others.length) {
      setMsg("لا توجد مجموعة أخرى لنقل الطالب إليها");
      return;
    }
    const choices = others.map((g) => `${g.id}: ${g.name}`).join("\n");
    const raw = window.prompt(
      `نقل «${label}» إلى أي مجموعة؟\nأدخل رقم المجموعة:\n${choices}`,
      String(others[0].id),
    );
    if (raw === null) return;
    const targetId = Number(String(raw).trim().split(":")[0]);
    if (!Number.isFinite(targetId) || !others.some((g) => g.id === targetId)) {
      setMsg("رقم المجموعة غير صحيح");
      return;
    }
    setMsg("");
    try {
      await client.post(`/admin/groups/${open.id}/students/${studentUserId}/move/`, {
        target_group_id: targetId,
      });
      openGroup(open);
      load();
      loadPickers(true);
      setMsg("تم نقل الطالب");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر نقل الطالب");
    }
  }

  // Combined member rows: teachers first, then students.
  const memberRows = open
    ? [
        ...(groups.find((g) => g.id === open.id)?.teachers || []).map((t) => ({
          key: `t${t.id}`,
          linkId: t.id,
          userId: t.teacher_id,
          full_name: t.full_name,
          phone: t.phone,
          role: "teacher",
          subject_name: t.subject_name,
          account_active: t.account_active,
          subscription: null,
        })),
        ...students.map((s) => ({
          key: `s${s.id}`,
          linkId: null,
          userId: s.student_id,
          full_name: s.full_name,
          phone: s.phone,
          role: "student",
          subject_name: null,
          account_active: s.account_active,
          subscription: s.subscription,
        })),
      ]
    : [];

  return (
    <div>
      <div className="card" style={{ padding: 16, marginBottom: 16, display: "flex", gap: 8 }}>
        <input className="form-control" placeholder="اسم مجموعة جديدة" value={name}
          onChange={(e) => setName(e.target.value)} />
        <button className="btn btn-primary" onClick={create}>إنشاء</button>
      </div>

      {msg && !open ? <div className="banner" style={{ marginBottom: 12 }}>{msg}</div> : null}

      {groupsLoading && <div className="spinner">جاري تحميل المجموعات…</div>}

      {groups.map((g) => (
        <div key={g.id} className="card" style={{ padding: 16, marginBottom: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <div>
              <strong>{g.name}</strong>{" "}
              <span style={{ color: "var(--text-muted)", fontSize: 13 }}>
                ({g.student_count} طالب · {g.active_count} نشط · {g.expired_count} منتهي · {g.unsubscribed_count ?? 0} غير مشترك)
              </span>
              <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                مدرسون: {g.teachers?.map((t) => `${t.full_name} (${t.subject_name})`).join("، ") || "لا يوجد"}
              </div>
            </div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <button className="btn btn-ghost btn-sm" onClick={() => openGroup(g)}>إدارة</button>
              <button className="btn btn-secondary btn-sm" onClick={() => renameGroup(g)}>تعديل الاسم</button>
              <button
                className="btn btn-ghost btn-sm"
                style={{ color: "var(--error)" }}
                onClick={() => deleteGroup(g)}
              >
                حذف المجموعة
              </button>
            </div>
          </div>

          {open?.id === g.id && (
            <div style={{ marginTop: 16, borderTop: "1px solid var(--border)", paddingTop: 16 }}>
              {/* Add student — dropdown of students not in any group */}
              <div style={{ display: "flex", gap: 8, marginBottom: 8, flexWrap: "wrap" }}>
                <select className="form-control" style={{ flex: 1, minWidth: 220 }}
                  value={studentId} onChange={(e) => setStudentId(e.target.value)}>
                  <option value="">
                    اختر طالباً غير مضاف لأي مجموعة ({availableStudents.length})
                  </option>
                  {availableStudents.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.full_name} — {s.phone}
                      {s.subscription?.subscription_status === "active"
                        ? " (مشترك)"
                        : s.subscription?.subscription_status === "expired"
                          ? " (منتهي)"
                          : " (غير مشترك)"}
                    </option>
                  ))}
                </select>
                <button className="btn btn-secondary" onClick={addStudent}>إضافة طالب</button>
              </div>

              {/* Add teacher — subject follows the teacher's account subject(s) */}
              <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
                <select
                  className="form-control"
                  style={{ flex: 1, minWidth: 180 }}
                  value={teacherId}
                  onChange={(e) => pickTeacher(e.target.value)}
                >
                  <option value="">
                    اختر مدرساً ({teachersForSubject.length}
                    {subjectId ? " لمادة المختارة" : ""})
                  </option>
                  {teachersForSubject.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.full_name}
                      {t.taught_subject_name ? ` · ${t.taught_subject_name}` : ""}
                      {t.phone ? ` — ${t.phone}` : ""}
                    </option>
                  ))}
                </select>
                <select
                  className="form-control"
                  style={{ minWidth: 140 }}
                  value={subjectId}
                  onChange={(e) => {
                    const next = e.target.value;
                    setSubjectId(next);
                    if (!teacherId || !next) return;
                    const t = teachers.find((row) => String(row.id) === String(teacherId));
                    const ids = (t?.account_subject_ids?.length
                      ? t.account_subject_ids
                      : t?.taught_subject
                        ? [t.taught_subject]
                        : []
                    ).map(Number);
                    if (!ids.includes(Number(next))) setTeacherId("");
                  }}
                >
                  <option value="">المادة</option>
                  {(teacherId ? teacherSubjectOptions : subjects).map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
                <button className="btn btn-secondary" onClick={() => addTeacher()}>إضافة مدرس</button>
              </div>
              {teacherId && !teacherSubjectOptions.length ? (
                <div className="banner" style={{ marginBottom: 8 }}>
                  هذا المدرس بلا مادة في حسابه — عيّن مادته من تبويب المدرسين أولاً.
                </div>
              ) : null}

              {msg && <div className="banner">{msg}</div>}

              <table className="table">
                <thead>
                  <tr>
                    <th>الاسم</th>
                    <th>النوع</th>
                    <th>الاشتراك</th>
                    <th>مدة الاشتراك</th>
                    <th>ينتهي في</th>
                    <th>الحساب</th>
                    <th>إجراءات المجموعة</th>
                  </tr>
                </thead>
                <tbody>
                  {memberRows.map((m) => (
                    <tr key={m.key}>
                      <td>
                        {m.full_name}
                        <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{m.phone}</div>
                      </td>
                      <td>
                        {m.role === "teacher" ? (
                          <span className="badge" style={{ background: "#ede9fe", color: "#7c3aed" }}>
                            مدرس {m.subject_name ? `· ${m.subject_name}` : ""}
                          </span>
                        ) : (
                          <span className="badge" style={{ background: "#dbeafe", color: "#2563eb" }}>طالب</span>
                        )}
                      </td>
                      <td>
                        {m.role === "student" ? (
                          <span
                            className={`badge ${
                              m.subscription?.subscription_status === "active"
                                ? "badge-active"
                                : "badge-expired"
                            }`}
                          >
                            {m.subscription?.subscription_status === "active"
                              ? "مشترك"
                              : m.subscription?.subscription_status === "expired"
                                ? "منتهي"
                                : "غير مشترك"}
                          </span>
                        ) : (
                          <span style={{ color: "var(--text-muted)" }}>—</span>
                        )}
                      </td>
                      <td>
                        {m.role === "student" && m.subscription?.subscription_status === "active"
                          ? `${m.subscription.subscription_plan_label} (${m.subscription.subscription_days_remaining} يوم متبقي)`
                          : "—"}
                      </td>
                      <td>
                        {m.role === "student" && m.subscription?.subscription_end
                          ? m.subscription.subscription_end
                          : "—"}
                      </td>
                      <td>
                        <button
                          className={`btn btn-sm ${m.account_active ? "btn-ghost" : "btn-primary"}`}
                          onClick={() => toggleActive(m.userId, m.account_active, m.full_name)}
                          title={
                            m.account_active
                              ? "يوقف دخول الحساب للمنصة كلها — ليس الخروج من المجموعة فقط"
                              : "يعيد تفعيل الحساب"
                          }
                        >
                          {m.account_active ? "إيقاف الحساب" : "تفعيل الحساب"}
                        </button>
                      </td>
                      <td style={{ whiteSpace: "nowrap" }}>
                        {m.role === "teacher" ? (
                          <button
                            className="btn btn-sm btn-ghost"
                            style={{ color: "var(--error)" }}
                            onClick={() => removeTeacher(m.linkId, m.full_name)}
                          >
                            إزالة من المجموعة
                          </button>
                        ) : (
                          <>
                            <button
                              className="btn btn-sm btn-secondary"
                              onClick={() => moveStudent(m.userId, m.full_name)}
                            >
                              نقل
                            </button>{" "}
                            <button
                              className="btn btn-sm btn-ghost"
                              style={{ color: "var(--error)" }}
                              onClick={() => removeStudent(m.userId, m.full_name)}
                            >
                              إزالة
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

const DAY_OPTIONS = [
  [5, "السبت"],
  [6, "الأحد"],
  [0, "الاثنين"],
  [1, "الثلاثاء"],
  [2, "الأربعاء"],
  [3, "الخميس"],
  [4, "الجمعة"],
];

function saturdayKey(isoLocal) {
  if (!isoLocal) return "";
  const [datePart] = String(isoLocal).split("T");
  const [y, m, d] = datePart.split("-").map(Number);
  if (!y || !m || !d) return "";
  const utc = new Date(Date.UTC(y, m - 1, d));
  const delta = (utc.getUTCDay() + 1) % 7;
  utc.setUTCDate(utc.getUTCDate() - delta);
  return utc.toISOString().slice(0, 10);
}

function ScheduleTab() {
  const EMPTY = {
    title: "",
    title_override: "",
    session_type: "foundation",
    lesson: "",
    group: "",
    subject: "",
    start_time: "",
    duration_minutes: 60,
    status: "scheduled",
  };
  const [groups, setGroups] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [lessons, setLessons] = useState([]);
  const [form, setForm] = useState(EMPTY);
  const [editingId, setEditingId] = useState(null);
  const [originalSchedule, setOriginalSchedule] = useState(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [filterGroup, setFilterGroup] = useState("");
  const [filterOrphan, setFilterOrphan] = useState(false);
  const [windows, setWindows] = useState([]);
  const [closedSlots, setClosedSlots] = useState([]);
  const [closedDraft, setClosedDraft] = useState({ weekday: "5", start_time: "16:00", end_time: "18:00" });

  function load() {
    client.get("/admin/groups/").then((res) => setGroups(res.data.results || res.data));
    client.get("/sessions/").then((res) => setSessions(res.data.results || res.data));
  }
  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (!form.subject) {
      setLessons([]);
      return undefined;
    }
    let cancelled = false;
    client
      .get(`/subjects/${form.subject}/lessons/`)
      .then((res) => {
        if (!cancelled) setLessons(res.data.results || res.data || []);
      })
      .catch(() => {
        if (!cancelled) setLessons([]);
      });
    return () => {
      cancelled = true;
    };
  }, [form.subject]);

  const selectedGroup = groups.find((g) => String(g.id) === String(form.group));
  const subjectOptions = selectedGroup?.teachers?.length
    ? selectedGroup.teachers.map((t) => ({
        id: t.subject,
        name: t.subject_name,
        teacher_name: t.full_name,
        teacher_id: t.teacher_id,
      }))
    : [];
  const teacherId = subjectOptions.find((s) => String(s.id) === String(form.subject))?.teacher_id;
  const weekKey = saturdayKey(form.start_time);
  // Dedupe subjects if multiple teachers somehow share names
  const uniqueSubjects = [];
  const seen = new Set();
  subjectOptions.forEach((s) => {
    if (!seen.has(s.id)) {
      seen.add(s.id);
      uniqueSubjects.push(s);
    }
  });
  const pickedSubject = uniqueSubjects.find((s) => String(s.id) === String(form.subject));
  const lessonTitles = [...new Set(lessons.map((l) => (l.title || "").trim()).filter(Boolean))];

  useEffect(() => {
    if (!teacherId || !weekKey) {
      setWindows([]);
      setClosedSlots([]);
      return undefined;
    }
    let cancelled = false;
    client
      .get("/teacher/availability/", { params: { teacher: teacherId, week: weekKey } })
      .then((res) => {
        if (cancelled) return;
        setWindows(res.data?.slots || []);
        setClosedSlots(res.data?.closed || []);
      })
      .catch(() => {
        if (!cancelled) {
          setWindows([]);
          setClosedSlots([]);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [teacherId, weekKey]);

  function minutesOf(value) {
    const [h, m] = String(value || "").slice(0, 5).split(":").map(Number);
    return (h || 0) * 60 + (m || 0);
  }

  function timeFitsTeacher() {
    if (!form.start_time || !teacherId) return "";
    const [datePart, timePart] = String(form.start_time).split("T");
    const [y, m, d] = datePart.split("-").map(Number);
    const [hh, mm] = (timePart || "00:00").split(":").map(Number);
    if (!y || !m || !d) return "";
    const utc = new Date(Date.UTC(y, m - 1, d));
    const jsDay = utc.getUTCDay();
    const weekday = jsDay === 0 ? 6 : jsDay - 1;
    const startMin = (hh || 0) * 60 + (mm || 0);
    const endMin = startMin + (Number(form.duration_minutes) || 60);
    const blocked = closedSlots.some((row) => {
      if (Number(row.weekday) !== weekday) return false;
      return minutesOf(row.start_time) < endMin && minutesOf(row.end_time) > startMin;
    });
    if (blocked) return "هذا الوقت مغلق من الإدارة في هذا الأسبوع.";
    const dayWindows = windows.filter((row) => Number(row.weekday) === weekday);
    if (!windows.length) return "المدرس لم يحدد مواعيده لهذا الأسبوع.";
    const inside = dayWindows.some(
      (row) => minutesOf(row.start_time) <= startMin && minutesOf(row.end_time) >= endMin,
    );
    if (!inside) return "هذا الوقت خارج مواعيد المدرس في هذا الأسبوع.";
    return "";
  }

  function set(k, v) {
    setForm((f) => {
      const next = { ...f, [k]: v };
      if (k === "group") next.subject = "";
      return next;
    });
  }

  function resetForm() {
    setForm(EMPTY);
    setEditingId(null);
    setOriginalSchedule(null);
    setMsg("");
  }

  async function save() {
    setMsg("");
    if (!form.group || !form.subject || !form.start_time) {
      setMsg("اختر المجموعة والمادة وموعد الحصة");
      return;
    }
    if (form.session_type === "extra" && !(form.title_override || "").trim()) {
      setMsg("للحصة الإضافية اكتب العنوان (مثال: المثلثات — حصة إضافية)");
      return;
    }
    const scheduleChanged =
      !editingId ||
      !originalSchedule ||
      form.start_time !== originalSchedule.start_time ||
      Number(form.duration_minutes || 60) !== Number(originalSchedule.duration_minutes || 60);
    if (scheduleChanged) {
      const fit = timeFitsTeacher();
      if (fit) {
        setMsg(fit);
        return;
      }
    }
    setBusy(true);
    const startIso = riyadhDatetimeLocalToIso(form.start_time) || form.start_time;
    const payload = {
      title: (form.title || "").trim(),
      title_override: (form.title_override || "").trim(),
      session_type: form.session_type || "foundation",
      lesson: form.lesson ? Number(form.lesson) : null,
      group: Number(form.group),
      subject: Number(form.subject),
      start_time: startIso,
      duration_minutes: Number(form.duration_minutes) || 60,
      status: form.status,
    };
    try {
      if (editingId) {
        await client.patch(`/sessions/${editingId}/`, payload);
      } else {
        await client.post("/sessions/", payload);
      }
      setMsg(editingId ? "تم تحديث الحصة" : "تم حفظ الحصة");
      resetForm();
      load();
    } catch (e) {
      const detail =
        e.response?.data?.start_time?.[0] ||
        e.response?.data?.title_override?.[0] ||
        e.response?.data?.detail ||
        "تعذّر حفظ الحصة";
      setMsg(detail);
    } finally {
      setBusy(false);
    }
  }

  function editSession(s) {
    setEditingId(s.id);
    setMsg("");
    const startLocal = toDatetimeLocalValue(s.start_time);
    setOriginalSchedule({
      start_time: startLocal,
      duration_minutes: s.duration_minutes,
    });
    setForm({
      title: s.title || "",
      title_override: s.title_override || "",
      session_type: s.session_type || "foundation",
      lesson: s.lesson ? String(s.lesson) : "",
      group: s.group ? String(s.group) : "",
      subject: s.subject ? String(s.subject) : "",
      start_time: startLocal,
      duration_minutes: s.duration_minutes,
      status: s.status,
    });
  }

  async function remove(id) {
    if (!window.confirm("حذف هذه الحصة من الجدول؟")) return;
    await client.delete(`/sessions/${id}/`);
    if (editingId === id) resetForm();
    load();
  }

  return (
    <div>
      <div className="banner" style={{ marginBottom: 16 }}>
        أنت (المدير فقط) ترتّب جدول الحصص. عند الحفظ تُجهَّز الحصة المباشرة تلقائيًا، والمدرس وطلاب المجموعة يضغطون «ادخل الحصة» لفتح رابطهم الشخصي.
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(280px, 380px) 1fr", gap: 24 }}>
        <div className="card" style={{ padding: 24, height: "fit-content" }}>
          <h3 style={{ marginBottom: 16 }}>{editingId ? "تعديل حصة" : "إضافة حصة للجدول"}</h3>

          <div className="form-group">
            <label>نوع الحصة</label>
            <select
              className="form-control"
              value={form.session_type}
              onChange={(e) => set("session_type", e.target.value)}
            >
              <option value="foundation">تأسيس (من جدول المادة)</option>
              <option value="extra">حصة إضافية</option>
            </select>
          </div>

          {form.session_type === "extra" && (
            <>
              <div className="form-group">
                <label>عنوان الحصة الإضافية</label>
                <input
                  className="form-control"
                  value={form.title_override}
                  onChange={(e) => set("title_override", e.target.value)}
                  placeholder="مثال: المثلثات — حصة إضافية"
                />
              </div>
              <div className="form-group">
                <label>ربط اختياري بدرس تأسيس (للعرض فقط)</label>
                <select
                  className="form-control"
                  value={form.lesson || ""}
                  onChange={(e) => set("lesson", e.target.value)}
                  disabled={!form.subject}
                >
                  <option value="">بدون ربط</option>
                  {lessons.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.order_number}. {l.title}
                    </option>
                  ))}
                </select>
              </div>
            </>
          )}

          <div className="form-group">
            <label>المجموعة</label>
            <select className="form-control" value={form.group} onChange={(e) => set("group", e.target.value)}>
              <option value="">اختر…</option>
              {groups.map((g) => (
                <option key={g.id} value={g.id}>{g.name}</option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label>المادة</label>
            <select
              className="form-control"
              value={form.subject}
              onChange={(e) => set("subject", e.target.value)}
              disabled={!form.group}
            >
              <option value="">اختر…</option>
              {uniqueSubjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}{s.teacher_name ? ` — ${s.teacher_name}` : ""}
                </option>
              ))}
            </select>
            {form.group && uniqueSubjects.length === 0 && (
              <div className="error-text">لا يوجد مدرس مربوط بهذه المجموعة. أضف مدرساً من تبويب المجموعات أولاً.</div>
            )}
            {pickedSubject?.teacher_name && (
              <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>
                المدرس المعتمد: {pickedSubject.teacher_name}
              </div>
            )}
          </div>

          <div className="form-group">
            <label>اسم الحصة</label>
            {form.subject && lessonTitles.length > 0 && (
              <select
                className="form-control"
                style={{ marginBottom: 8 }}
                value={lessonTitles.includes(form.title) ? form.title : ""}
                onChange={(e) => {
                  if (e.target.value) set("title", e.target.value);
                }}
              >
                <option value="">اختر من دروس المادة…</option>
                {lessonTitles.map((title) => (
                  <option key={title} value={title}>{title}</option>
                ))}
              </select>
            )}
            <input
              className="form-control"
              list={form.subject ? `session-lesson-titles-${form.subject}` : undefined}
              value={form.title}
              onChange={(e) => set("title", e.target.value)}
              placeholder={
                form.subject
                  ? "أو اكتب اسماً جديداً للحصة"
                  : "اختر المادة أولاً — ثم اختر درساً أو اكتب اسماً"
              }
              disabled={!form.subject && !editingId}
            />
            {form.subject && (
              <datalist id={`session-lesson-titles-${form.subject}`}>
                {lessonTitles.map((title) => (
                  <option key={title} value={title} />
                ))}
              </datalist>
            )}
            <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>
              يمكنك اختيار اسم درس موجود أو كتابة اسم جديد. إذا تُرك فارغًا يظهر اسم المادة.
            </div>
          </div>

          <div className="form-group">
            <label>موعد الحصة (بتوقيت السعودية)</label>
            <input
              type="datetime-local"
              className="form-control"
              value={form.start_time}
              onChange={(e) => set("start_time", e.target.value)}
            />
            <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>
              أدخل الساعة بتوقيت السعودية (مكة).{" "}
              {form.start_time ? egyptClockHintFromRiyadhLocal(form.start_time) : null}
            </div>
          </div>

          {teacherId && weekKey && (
            <div className="banner" style={{ marginBottom: 12 }}>
              <div>أسبوع {weekKey}</div>
              {windows.length === 0 ? (
                <div>لا مواعيد محفوظة لهذا المدرس في هذا الأسبوع.</div>
              ) : (
                <div>
                  المواعيد المتاحة:{" "}
                  {windows.map((row) => `${DAY_OPTIONS.find((d) => d[0] === Number(row.weekday))?.[1] || ""} ${String(row.start_time).slice(0, 5)}–${String(row.end_time).slice(0, 5)}`).join(" · ")}
                </div>
              )}
              <div style={{ marginTop: 8 }}>أوقات تغلقها الإدارة هذا الأسبوع:</div>
              {closedSlots.length === 0 && <div>لا يوجد إغلاق.</div>}
              {closedSlots.map((row) => (
                <div key={row.id || `${row.weekday}-${row.start_time}`}>
                  {DAY_OPTIONS.find((d) => d[0] === Number(row.weekday))?.[1]} {String(row.start_time).slice(0, 5)}–{String(row.end_time).slice(0, 5)}
                </div>
              ))}
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 8 }}>
                <select className="form-control" style={{ width: 120 }} value={closedDraft.weekday} onChange={(e) => setClosedDraft((d) => ({ ...d, weekday: e.target.value }))}>
                  {DAY_OPTIONS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                </select>
                <input type="time" className="form-control" style={{ width: 120 }} value={closedDraft.start_time} onChange={(e) => setClosedDraft((d) => ({ ...d, start_time: e.target.value }))} />
                <input type="time" className="form-control" style={{ width: 120 }} value={closedDraft.end_time} onChange={(e) => setClosedDraft((d) => ({ ...d, end_time: e.target.value }))} />
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={async () => {
                    const next = [
                      ...closedSlots.map((row) => ({
                        weekday: Number(row.weekday),
                        start_time: String(row.start_time).slice(0, 5),
                        end_time: String(row.end_time).slice(0, 5),
                      })),
                      {
                        weekday: Number(closedDraft.weekday),
                        start_time: closedDraft.start_time,
                        end_time: closedDraft.end_time,
                      },
                    ];
                    await client.put("/admin/closed-windows/", { teacher: teacherId, week: weekKey, slots: next });
                    setClosedSlots(next);
                  }}
                >
                  إغلاق هذا الوقت
                </button>
                {closedSlots.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={async () => {
                      await client.put("/admin/closed-windows/", { teacher: teacherId, week: weekKey, slots: [] });
                      setClosedSlots([]);
                    }}
                  >
                    مسح الإغلاق
                  </button>
                )}
              </div>
            </div>
          )}

          <div className="form-group">
            <label>المدة (دقيقة)</label>
            <input
              type="number"
              className="form-control"
              style={{ width: 120 }}
              value={form.duration_minutes}
              min={15}
              step={5}
              onChange={(e) => set("duration_minutes", e.target.value)}
            />
          </div>

          <div className="form-group">
            <label>الحالة</label>
            <div className="filter-row">
              {[["scheduled", "مجدولة"], ["live", "مباشر الآن"], ["done", "منتهية"]].map(([v, t]) => (
                <span
                  key={v}
                  className={`chip ${form.status === v ? "active" : ""}`}
                  onClick={() => set("status", v)}
                >
                  {t}
                </span>
              ))}
            </div>
          </div>

          {msg && <div className="banner">{msg}</div>}
          <div style={{ display: "flex", gap: 8 }}>
            <button className="btn btn-primary" style={{ flex: 1 }} disabled={busy} onClick={() => save()}>
              {busy
                ? "…"
                : editingId
                  ? "حفظ التعديل"
                  : form.session_type === "extra"
                    ? "إضافة حصة إضافية"
                    : "إضافة الحصة"}
            </button>
            {editingId && (
              <button className="btn btn-ghost" onClick={resetForm}>إلغاء</button>
            )}
          </div>
        </div>

        <div>
          {(() => {
            const visible = sessions.filter((s) => {
              if (filterGroup && String(s.group) !== String(filterGroup)) return false;
              if (filterOrphan && (s.teacher || s.teacher_name)) return false;
              return true;
            });
            return (
              <>
          <div className="section-title">الحصص ({visible.length})</div>
          <div className="filter-row" style={{ marginBottom: 12 }}>
            <span className={`chip ${filterGroup === "" && !filterOrphan ? "active" : ""}`} onClick={() => { setFilterGroup(""); setFilterOrphan(false); }}>كل المجموعات</span>
            <span
              className={`chip ${filterOrphan ? "active" : ""}`}
              onClick={() => { setFilterOrphan((v) => !v); }}
              title="حصص بلا مدرس معيّن"
            >
              بدون مدرس
            </span>
            {filterOrphan && visible.length > 0 && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={async () => {
                  if (!window.confirm(`حذف ${visible.length} حصة بدون مدرس؟`)) return;
                  for (const s of visible) {
                    try {
                      await client.delete(`/sessions/${s.id}/`);
                    } catch {
                      /* continue */
                    }
                  }
                  setMsg("تم تنظيف الحصص اليتيمة");
                  load();
                }}
              >
                حذف الكل الظاهر
              </button>
            )}
            {groups.map((g) => (
              <span
                key={g.id}
                className={`chip ${String(filterGroup) === String(g.id) ? "active" : ""}`}
                onClick={() => { setFilterGroup(String(g.id)); setFilterOrphan(false); }}
              >
                {g.name}
              </span>
            ))}
          </div>
          {visible.length === 0 && (
            <p style={{ color: "var(--text-muted)" }}>لا توجد حصص في هذا العرض.</p>
          )}
          {visible.map((s) => {
            const when = formatSessionWhen(s.start_time);
            const subjectKey = resolveSubjectKey(s);
            return (
              <div
                key={s.id}
                className="card session-card session-skin"
                data-subject={subjectKey}
                style={{ padding: 16, marginBottom: 12, display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}
              >
                <div className="session-number" aria-label={`الحصة رقم ${s.session_number}`}>
                  {s.session_number ?? "—"}
                </div>
                <div style={{ minWidth: 140 }}>
                  <div className="session-date">
                    <div className="session-card__time session-date__time">{when.time}</div>
                    {when.hijri ? (
                      <div className="session-date__hijri">{when.hijri}</div>
                    ) : null}
                    <div className="session-date__gregorian">{when.gregorian}</div>
                  </div>
                </div>
                <div style={{ flex: 1, minWidth: 160 }}>
                  <strong className="session-card__title">{sessionDisplayTitle(s)}</strong>{" "}
                  {(s.is_extra || s.session_type === "extra") && (
                    <span className="badge" style={{ marginInlineStart: 6 }}>حصة إضافية</span>
                  )}
                  {effectiveSessionStatus(s) === "live" && <span className="badge badge-live">مباشر</span>}
                  <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                    {s.subject_name}
                    {s.session_number != null ? ` · #${s.session_number}` : ""}
                    {" · "}{s.group_name || "—"} · {s.teacher_name || "بدون مدرس"} · {s.duration_minutes} د
                    {s.join_mode === "bbb" || s.join_mode === "zoom" || s.zoom_link
                      ? " · جاهزة للدخول"
                      : " · بانتظار التفعيل"}
                  </div>
                </div>
                <button className="btn btn-ghost btn-sm" onClick={() => editSession(s)}>تعديل</button>
                <button className="btn btn-ghost btn-sm" onClick={() => remove(s.id)}>حذف</button>
              </div>
            );
          })}
              </>
            );
          })()}
        </div>
      </div>
    </div>
  );
}

function SubsTab() {
  const [subs, setSubs] = useState([]);
  useEffect(() => {
    client.get("/admin/subscriptions/").then((res) => setSubs(res.data.results || res.data));
  }, []);
  return (
    <table className="table">
      <thead><tr><th>الطالب</th><th>الباقة</th><th>ينتهي</th><th>الحالة</th></tr></thead>
      <tbody>
        {subs.map((s) => (
          <tr key={s.id}>
            <td>{s.student_name}</td>
            <td>{s.plan}</td>
            <td>{s.end_date}</td>
            <td>
              <span className={`badge ${s.is_active ? "badge-active" : "badge-expired"}`}>
                {s.is_active ? "نشط" : "منتهي"}
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function PaymentsTab() {
  const [payments, setPayments] = useState([]);
  useEffect(() => {
    let cancelled = false;
    async function loadAll() {
      const rows = [];
      let url = "/admin/payments/";
      while (url) {
        const res = await client.get(url);
        const page = res.data;
        if (Array.isArray(page)) {
          rows.push(...page);
          break;
        }
        rows.push(...(page.results || []));
        url = page.next ? page.next.replace(/^.*\/api/, "") : "";
      }
      if (!cancelled) setPayments(rows);
    }
    loadAll().catch(() => {
      if (!cancelled) setPayments([]);
    });
    return () => {
      cancelled = true;
    };
  }, []);
  return (
    <div className="card" style={{ padding: 12, overflowX: "auto" }}>
      <table className="table">
        <thead>
          <tr>
            <th>الطالب</th>
            <th>ماذا دفع</th>
            <th>المبلغ</th>
            <th>الباقة</th>
            <th>الوسيلة</th>
            <th>الحالة</th>
            <th>التاريخ</th>
          </tr>
        </thead>
        <tbody>
          {payments.map((p) => (
            <tr key={p.id}>
              <td>{p.student_name}</td>
              <td>{p.payment_label || "—"}</td>
              <td>{p.amount} ر.س</td>
              <td>{p.plan}</td>
              <td>{p.method_label || p.method}</td>
              <td>{p.status_label || p.status}</td>
              <td>
                {p.paid_at
                  ? new Date(p.paid_at).toLocaleString("ar-EG", {
                      dateStyle: "medium",
                      timeStyle: "short",
                    })
                  : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
