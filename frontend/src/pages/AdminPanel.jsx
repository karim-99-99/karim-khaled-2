import { useEffect, useState } from "react";
import client, { warmApi } from "../api/client";
import { resolveSubjectKey } from "../theme/subjects";
import { formatSessionWhen, sessionDisplayTitle, effectiveSessionStatus, toDatetimeLocalValue } from "../utils/sessionDate";

function contactLabel(account) {
  return account.email || "—";
}

export default function AdminPanel() {
  const [tab, setTab] = useState("accounts");
  return (
    <div>
      <h1 style={{ fontSize: 28, marginBottom: 20 }}>لوحة المدير</h1>
      <div className="filter-row">
        {[
          ["accounts", "كل الحسابات"],
          ["groups", "المجموعات"],
          ["schedule", "جدول الحصص"],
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
      {tab === "parent-reports" && <ParentReportsTab />}
      {tab === "subs" && <SubsTab />}
      {tab === "payments" && <PaymentsTab />}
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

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

  async function toggleActive(userId, current) {
    try {
      await client.patch(`/admin/users/${userId}/set-active/`, { is_active: !current });
      patchStudent(userId, { is_active: !current });
      patchTeacher(userId, { is_active: !current });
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
  const pending = data.students.filter(isPending).filter(filterFn);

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
                  <th>مدة اشتراك الطالب</th>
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
          <table className="table">
            <thead>
              <tr>
                <th>الاسم</th>
                <th>الجوال</th>
                <th>المنطقة</th>
                <th>المدرسة</th>
                <th>النوع</th>
                <th>الاشتراك</th>
                <th>مدة الاشتراك</th>
                <th>ينتهي في</th>
                <th>المجموعات</th>
                <th>ولي الأمر (تليجرام)</th>
                <th>كلمة المرور</th>
                <th>الحساب</th>
              </tr>
            </thead>
            <tbody>
              {students.map((s) => (
                <tr key={s.id}>
                  <td>
                    <strong>{s.full_name || "—"}</strong>{" "}
                    <span style={{ color: "var(--text-muted)", fontSize: 11 }}>#{s.id}</span>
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
                    {s.subscription.subscription_status === "active"
                      ? `${s.subscription.subscription_plan_label} (${s.subscription.subscription_days_remaining} يوم)`
                      : "—"}
                  </td>
                  <td>{s.subscription.subscription_end || "—"}</td>
                  <td>
                    {s.groups.length ? s.groups.join("، ") : <span style={{ color: "var(--text-muted)" }}>بدون مجموعة</span>}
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
                      onClick={() => toggleActive(s.id, s.is_active)}>
                      {s.is_active ? "مُفعّل (إيقاف)" : "موقوف (تفعيل)"}
                    </button>{" "}
                    <button className="btn btn-sm btn-secondary" onClick={() => grantSubscription(s.id)}>
                      مدة التفعيل
                    </button>{" "}
                    <button className="btn btn-sm btn-ghost" style={{ color: "var(--error)" }}
                      onClick={() => deleteAccount(s)}>
                      حذف
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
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
                      value={t.subject_role || "secondary"}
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
                      onClick={() => toggleActive(t.id, t.is_active)}>
                      {t.is_active ? "مُفعّل (إيقاف)" : "موقوف (تفعيل)"}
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

function PendingRow({ account, subjects, onDone }) {
  const [role, setRole] = useState(account.role || "student");
  const [subjectId, setSubjectId] = useState(account.subject_id || "");
  const [days, setDays] = useState("30");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function activate() {
    setErr("");
    if (role === "teacher" && !subjectId) {
      setErr("اختر المادة");
      return;
    }
    if (role === "student" && !(Number(days) > 0)) {
      setErr("حدد مدة التفعيل بالأيام");
      return;
    }
    setBusy(true);
    try {
      await client.patch(`/admin/users/${account.id}/set-role/`, {
        role,
        taught_subject: role === "teacher" ? Number(subjectId) : null,
        subject_role: role === "teacher" ? "main" : undefined,
      });
      if (role === "student" && Number(days) > 0) {
        await client.post(`/admin/users/${account.id}/grant-subscription/`, {
          days: Number(days),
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
          <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 140 }}>
            <select
              className="form-control"
              value={["30", "90", "180", "365"].includes(String(days)) ? String(days) : "custom"}
              onChange={(e) => {
                if (e.target.value === "custom") setDays("");
                else setDays(e.target.value);
              }}
            >
              <option value="30">30 يوم</option>
              <option value="90">90 يوم</option>
              <option value="180">180 يوم</option>
              <option value="365">365 يوم</option>
              <option value="custom">مخصص…</option>
            </select>
            {!["30", "90", "180", "365"].includes(String(days)) && (
              <input
                className="form-control"
                style={{ width: 110 }}
                type="number"
                min="1"
                value={days}
                onChange={(e) => setDays(e.target.value)}
                placeholder="عدد الأيام"
              />
            )}
          </div>
        ) : (
          <span style={{ color: "var(--text-muted)" }}>—</span>
        )}
      </td>
      <td style={{ whiteSpace: "nowrap" }}>
        <button className="btn btn-sm btn-primary" disabled={busy} onClick={activate}>
          {busy ? "…" : "تفعيل الحساب"}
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
    if (!name) return;
    await client.post("/admin/groups/", { name });
    setName("");
    load();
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

  async function addTeacher() {
    if (!teacherId || !subjectId) {
      setMsg("اختر المدرس والمادة");
      return;
    }
    setMsg("");
    try {
      await client.post(`/admin/groups/${open.id}/teachers/`, {
        teacher_id: Number(teacherId),
        subject: Number(subjectId),
      });
      setTeacherId("");
      setSubjectId("");
      load();
      setMsg("تمت إضافة المدرس");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر إضافة المدرس");
    }
  }

  async function toggleActive(userId, current) {
    await client.patch(`/admin/users/${userId}/set-active/`, { is_active: !current });
    openGroup(open);
    loadPickers(true);
  }

  // Combined member rows: teachers first, then students.
  const memberRows = open
    ? [
        ...(groups.find((g) => g.id === open.id)?.teachers || []).map((t) => ({
          key: `t${t.id}`,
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

      {groupsLoading && <div className="spinner">جاري تحميل المجموعات…</div>}

      {groups.map((g) => (
        <div key={g.id} className="card" style={{ padding: 16, marginBottom: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div>
              <strong>{g.name}</strong>{" "}
              <span style={{ color: "var(--text-muted)", fontSize: 13 }}>
                ({g.student_count} طالب · {g.active_count} نشط · {g.expired_count} منتهي)
              </span>
              <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                مدرسون: {g.teachers?.map((t) => `${t.full_name} (${t.subject_name})`).join("، ") || "لا يوجد"}
              </div>
            </div>
            <button className="btn btn-ghost btn-sm" onClick={() => openGroup(g)}>إدارة</button>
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
                      {s.subscription.subscription_status === "active" ? " (مشترك)" : " (غير مشترك)"}
                    </option>
                  ))}
                </select>
                <button className="btn btn-secondary" onClick={addStudent}>إضافة طالب</button>
              </div>

              {/* Add teacher — dropdown of teachers + subject */}
              <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
                <select className="form-control" style={{ flex: 1, minWidth: 180 }}
                  value={teacherId} onChange={(e) => setTeacherId(e.target.value)}>
                  <option value="">اختر مدرساً ({teachers.length})</option>
                  {teachers.map((t) => (
                    <option key={t.id} value={t.id}>{t.full_name} — {t.phone}</option>
                  ))}
                </select>
                <select className="form-control" style={{ minWidth: 140 }}
                  value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
                  <option value="">المادة</option>
                  {subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
                <button className="btn btn-secondary" onClick={addTeacher}>إضافة مدرس</button>
              </div>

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
                          <span className={`badge ${m.subscription?.subscription_status === "active" ? "badge-active" : "badge-expired"}`}>
                            {m.subscription?.subscription_status === "active" ? "مشترك" : "غير مشترك"}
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
                          onClick={() => toggleActive(m.userId, m.account_active)}
                        >
                          {m.account_active ? "مُفعّل ✓ (إيقاف)" : "موقوف (تفعيل)"}
                        </button>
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
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [filterGroup, setFilterGroup] = useState("");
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
    setMsg("");
  }

  async function save(confirmOverlap = false) {
    setMsg("");
    if (!form.group || !form.subject || !form.start_time) {
      setMsg("اختر المجموعة والمادة وموعد الحصة");
      return;
    }
    if (form.session_type === "extra" && !(form.title_override || "").trim()) {
      setMsg("للحصة الإضافية اكتب العنوان (مثال: المثلثات — حصة إضافية)");
      return;
    }
    const fit = timeFitsTeacher();
    if (fit) {
      setMsg(fit);
      return;
    }
    setBusy(true);
    const payload = {
      title: (form.title || "").trim(),
      title_override: (form.title_override || "").trim(),
      session_type: form.session_type || "foundation",
      lesson: form.lesson ? Number(form.lesson) : null,
      group: Number(form.group),
      subject: Number(form.subject),
      start_time: form.start_time,
      duration_minutes: Number(form.duration_minutes) || 60,
      status: form.status,
      confirm_overlap: confirmOverlap || undefined,
    };
    try {
      if (editingId) {
        await client.patch(`/sessions/${editingId}/`, payload);
      } else {
        await client.post("/sessions/", payload);
      }
      resetForm();
      load();
    } catch (e) {
      const detail =
        e.response?.data?.start_time?.[0] ||
        e.response?.data?.title_override?.[0] ||
        e.response?.data?.detail ||
        "تعذّر حفظ الحصة";
      if (String(detail).includes("تحذير") && !confirmOverlap) {
        if (window.confirm(`${detail}\n\nالمتابعة رغم التعارض؟`)) {
          await save(true);
          return;
        }
      }
      setMsg(detail);
    } finally {
      setBusy(false);
    }
  }

  function editSession(s) {
    setEditingId(s.id);
    setMsg("");
    setForm({
      title: s.title || "",
      title_override: s.title_override || "",
      session_type: s.session_type || "foundation",
      lesson: s.lesson ? String(s.lesson) : "",
      group: s.group ? String(s.group) : "",
      subject: s.subject ? String(s.subject) : "",
      start_time: toDatetimeLocalValue(s.start_time),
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
        أنت (المدير فقط) ترتّب جدول الحصص. عند الحفظ تُجهَّز حصة BigBlueButton تلقائيًا، والمدرس وطلاب المجموعة يضغطون «ادخل الحصة» فيحصل كل واحد على رابطه.
        المدرس يضيف فقط رابط Zoom من لوحته.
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
            <label>موعد الحصة</label>
            <input
              type="datetime-local"
              className="form-control"
              value={form.start_time}
              onChange={(e) => set("start_time", e.target.value)}
            />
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
          <div className="section-title">الحصص ({sessions.filter((s) => !filterGroup || String(s.group) === String(filterGroup)).length})</div>
          <div className="filter-row" style={{ marginBottom: 12 }}>
            <span className={`chip ${filterGroup === "" ? "active" : ""}`} onClick={() => setFilterGroup("")}>كل المجموعات</span>
            {groups.map((g) => (
              <span
                key={g.id}
                className={`chip ${String(filterGroup) === String(g.id) ? "active" : ""}`}
                onClick={() => setFilterGroup(String(g.id))}
              >
                {g.name}
              </span>
            ))}
          </div>
          {sessions.filter((s) => !filterGroup || String(s.group) === String(filterGroup)).length === 0 && (
            <p style={{ color: "var(--text-muted)" }}>لا توجد حصص في هذا العرض.</p>
          )}
          {sessions.filter((s) => !filterGroup || String(s.group) === String(filterGroup)).map((s) => {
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
                    {s.join_mode === "bbb" ? " · لايف BBB جاهز" : s.zoom_link ? " · رابط احتياطي" : " · بانتظار تفعيل BBB"}
                  </div>
                </div>
                <button className="btn btn-ghost btn-sm" onClick={() => editSession(s)}>تعديل</button>
                <button className="btn btn-ghost btn-sm" onClick={() => remove(s.id)}>حذف</button>
              </div>
            );
          })}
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
    client.get("/admin/payments/").then((res) => setPayments(res.data.results || res.data));
  }, []);
  return (
    <table className="table">
      <thead><tr><th>الطالب</th><th>الباقة</th><th>الوسيلة</th><th>الحالة</th></tr></thead>
      <tbody>
        {payments.map((p) => (
          <tr key={p.id}>
            <td>{p.student_name}</td>
            <td>{p.plan}</td>
            <td>{p.method}</td>
            <td>{p.status}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
