import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import client from "../api/client";
import "./AdminStudents.css";

const FILTERS = [
  ["all", "الكل"],
  ["ng", "بدون مجموعة"],
  ["late", "قسط متأخر"],
  ["end", "انتهى المجاني"],
  ["try", "في المجاني"],
  ["sub", "مشترك"],
  ["new", "لم يبدأ"],
  ["off", "موقوف"],
  ["nm", "الاسم ناقص"],
];

const RAIL = [
  ["/admin/students", "الطلاب", true],
  ["/admin/follow", "المتابعة", true],
  ["/admin/groups", "المجموعات", true],
  ["/admin/panel?tab=schedule", "جدول الحصص", true],
  ["/admin/lessons", "فتح الدروس", false],
  ["/admin/payments", "المدفوعات", true],
  ["/admin/panel?tab=subs", "الاشتراكات", false],
  ["/admin/panel?tab=parent-reports", "تقارير الأولياء", false],
  ["/admin/panel?tab=accounts", "المدرسون", false],
  ["/admin/panel?tab=schedule", "قفل المواعيد", false],
  ["/admin/panel?tab=accounts", "وضع التجربة", false],
  ["/admin/panel?tab=accounts", "الإعدادات", false],
];

function Rail() {
  const [open, setOpen] = useState(false);
  return (
    <nav className={`ad-rail ${open ? "open" : ""}`} aria-label="أقسام لوحة المدير">
      {RAIL.map(([to, label, primary]) => (
        <Link key={label} to={to} className={primary ? "" : "desk"} aria-current={label === "الطلاب" ? "page" : undefined}>
          {label}
        </Link>
      ))}
      <button type="button" className="more" aria-expanded={open} onClick={() => setOpen((v) => !v)}>المزيد</button>
    </nav>
  );
}

export default function AdminStudents() {
  const { studentId } = useParams();
  return (
    <div className="ad">
      <div className="ad-shell">
        <Rail />
        <main>{studentId ? <StudentFile id={studentId} /> : <StudentList />}</main>
      </div>
    </div>
  );
}

function StudentList() {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ results: [], counts: {}, count: 0 });
  const [picked, setPicked] = useState([]);
  const [groups, setGroups] = useState([]);
  const [groupId, setGroupId] = useState("");
  const [msg, setMsg] = useState("");

  function load() {
    client.get("/admin/students/", { params: { q, filter, page } }).then((res) => setData(res.data));
  }

  useEffect(() => {
    load();
  }, [q, filter, page]);

  useEffect(() => {
    client.get("/admin/groups/").then((res) => setGroups(res.data.results || res.data || []));
  }, []);

  async function assign() {
    if (!groupId || !picked.length) return;
    const res = await client.post("/admin/students/assign/", { student_ids: picked, group_id: Number(groupId) });
    setMsg(res.data.detail || "تم نقل الطلاب");
    setPicked([]);
    load();
  }

  return (
    <div>
      <h1>الطلاب</h1>
      <div className="ad-find">
        <input type="search" aria-label="بحث" placeholder="ابحث بأي جزء من الاسم أو الجوال أو المدرسة" value={q} onChange={(e) => { setPage(1); setQ(e.target.value); }} />
      </div>
      <div className="ad-filters">
        {FILTERS.map(([key, label]) => (
          <button key={key} type="button" aria-pressed={filter === key} onClick={() => { setPage(1); setFilter(key); }}>
            {label} {data.counts?.[key] ?? 0}
          </button>
        ))}
      </div>
      {picked.length ? (
        <div className="ad-find">
          <select value={groupId} onChange={(e) => setGroupId(e.target.value)} aria-label="المجموعة">
            <option value="">اختر المجموعة</option>
            {groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
          </select>
          <button type="button" className="btn" onClick={assign}>إضافة للمجموعة</button>
        </div>
      ) : null}
      {msg ? <p className="ok">{msg}</p> : null}
      {data.results.map((row) => (
        <div className="ad-row" key={row.id}>
          <input type="checkbox" checked={picked.includes(row.id)} aria-label={`اختيار ${row.full_name}`} onChange={(e) => setPicked((cur) => e.target.checked ? [...cur, row.id] : cur.filter((id) => id !== row.id))} />
          <div>
            <Link to={`/admin/students/${row.id}`}>{row.full_name}</Link>
            {row.name_incomplete ? <span> الاسم ناقص</span> : null}
            {row.guardian_missing ? <span> رقم ولي الأمر ناقص</span> : null}
            <small dir="ltr">{row.phone || "—"}</small>
          </div>
          <div className="hide-sm">{row.school_name || "—"}<small>{row.city}</small></div>
          <div className="hide-sm">{row.group_name || "بدون مجموعة"}</div>
          <div>{row.status_label}{row.subscription_line ? <small>{row.subscription_line}</small> : null}</div>
          <Link className="btn sec" to={`/admin/students/${row.id}`}>الملف</Link>
        </div>
      ))}
      {!data.results.length ? <p>لا يوجد طلاب بهذا الاختيار.</p> : null}
      <div className="ad-find">
        <button type="button" className="btn sec" disabled={page <= 1} onClick={() => setPage(page - 1)}>السابق</button>
        <span>صفحة {page}</span>
        <button type="button" className="btn sec" disabled={page * 25 >= (data.count || 0)} onClick={() => setPage(page + 1)}>التالي</button>
      </div>
    </div>
  );
}

function StudentFile({ id }) {
  const navigate = useNavigate();
  const [tab, setTab] = useState("info");
  const [student, setStudent] = useState(null);
  const [groups, setGroups] = useState([]);
  const [groupId, setGroupId] = useState("");
  const [msg, setMsg] = useState("");
  const [bad, setBad] = useState("");
  const [phone, setPhone] = useState("");
  const [guardian, setGuardian] = useState("");
  const [password, setPassword] = useState("");
  const [days, setDays] = useState("30");
  const [confirmStop, setConfirmStop] = useState(false);
  const [confirmTrial, setConfirmTrial] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteName, setDeleteName] = useState("");
  const [unlocks, setUnlocks] = useState([]);

  function load() {
    client.get(`/admin/students/${id}/`).then((res) => {
      setStudent(res.data);
      setPhone(res.data.phone || "");
      setGuardian(res.data.guardian_phone || "");
      setGroupId(res.data.group_id ? String(res.data.group_id) : "");
    });
  }

  useEffect(() => {
    load();
    client.get("/admin/groups/").then((res) => setGroups(res.data.results || res.data || []));
    client.get("/admin/lesson-unlocks/", { params: { student_id: id } }).then((res) => setUnlocks(res.data.results || [])).catch(() => setUnlocks([]));
  }, [id]);

  async function move() {
    try {
      await client.post("/admin/students/assign/", { student_id: Number(id), group_id: Number(groupId) });
      setMsg("تم نقل الطالب");
      setBad("");
      load();
    } catch (err) {
      setBad(err.response?.data?.detail || "تعذّر النقل");
    }
  }

  async function savePhone() {
    try {
      await client.patch(`/admin/students/${id}/`, { phone });
      setMsg("تم حفظ الجوال");
      setBad("");
      load();
    } catch (err) {
      setBad(err.response?.data?.detail || "تعذّر حفظ الجوال");
    }
  }

  if (!student) return <p>جارٍ التحميل…</p>;

  return (
    <div className="ad-file">
      <button type="button" className="btn sec" onClick={() => navigate("/admin/students")}>كل الطلاب</button>
      <h1>{student.full_name}</h1>
      <p className="note">{student.status_label} · {student.group_name || "بدون مجموعة"}</p>
      {msg ? <p className="ok">{msg}</p> : null}
      {bad ? <p className="bad">{bad}</p> : null}
      <div className="ad-tabs">
        {[["info", "البيانات والمجموعة"], ["pay", "الاشتراك والدفعات"], ["les", "الدروس"], ["par", "ولي الأمر والتقارير"], ["acc", "الحساب"]].map(([key, label]) => (
          <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>
      {tab === "info" ? (
        <div>
          <p>الجوال: <bdi dir="ltr">{student.phone || "—"}</bdi></p>
          <p>المدرسة: {student.school_name || "—"}</p>
          <p>المجموعة: {student.group_name || "بدون مجموعة"}</p>
          <label>الجوال
            <input type="text" value={phone} onChange={(e) => setPhone(e.target.value)} dir="ltr" />
          </label>
          <button type="button" className="btn sec" onClick={savePhone}>حفظ الجوال</button>
          <label>نقل إلى
            <select value={groupId} onChange={(e) => setGroupId(e.target.value)}>
              <option value="">اختر المجموعة</option>
              {groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
            </select>
          </label>
          <button type="button" className="btn" onClick={move}>نقل</button>
        </div>
      ) : null}
      {tab === "pay" ? (
        <div>
          <p>{student.billing?.trial_active ? "في الأسبوع المجاني" : student.status_label}</p>
          {(student.payments || []).length ? student.payments.map((p) => (
            <p key={p.id}>{p.amount} · {p.status}</p>
          )) : <p className="note">لا توجد دفعات.</p>}
        </div>
      ) : null}
      {tab === "les" ? (
        <div>
          {unlocks.length ? unlocks.map((row) => (
            <p key={row.id}>{row.subject_name} · {row.lesson_title}</p>
          )) : <p className="note">لا توجد دروس فُتحت قبل موعدها.</p>}
        </div>
      ) : null}
      {tab === "par" ? (
        <div>
          {!student.guardian_phone ? <p className="bad">رقم ولي الأمر ناقص</p> : null}
          <p>جوال ولي الأمر: <bdi dir="ltr">{student.guardian_phone || "غير مسجل"}</bdi></p>
          <label>جوال ولي الأمر
            <input type="text" value={guardian} onChange={(e) => setGuardian(e.target.value)} dir="ltr" />
          </label>
          <button type="button" className="btn sec" onClick={async () => {
            try {
              await client.patch(`/admin/students/${id}/`, { guardian_phone: guardian });
              setMsg("تم حفظ جوال ولي الأمر");
              load();
            } catch (err) {
              setBad(err.response?.data?.detail || "تعذّر حفظ جوال ولي الأمر");
            }
          }}>حفظ جوال ولي الأمر</button>
        </div>
      ) : null}
      {tab === "acc" ? (
        <div>
          <label>كلمة المرور الجديدة
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <label>مدة الاشتراك بالأيام
            <input type="text" value={days} onChange={(e) => setDays(e.target.value)} />
          </label>
          <button type="button" className="btn sec" onClick={async () => {
            try {
              await client.post(`/admin/users/${id}/grant-subscription/`, { days: Number(days) });
              setMsg("تم تحديث مدة الاشتراك");
            } catch (err) {
              setBad(err.response?.data?.detail || "تعذّر تحديث المدة");
            }
          }}>حفظ مدة الاشتراك</button>
          <button type="button" className="btn sec" onClick={async () => {
            try {
              if (password.length < 8) {
                setBad("كلمة المرور يجب أن تكون 8 أحرف على الأقل");
                return;
              }
              await client.post(`/admin/users/${id}/set-password/`, { password });
              setMsg("تم تعيين كلمة المرور");
            } catch (err) {
              setBad(err.response?.data?.detail || "تعذّر تعيين كلمة المرور");
            }
          }}>حفظ كلمة المرور</button>
          <p>
            <button type="button" className="btn red" onClick={async () => {
              if (!confirmStop) { setConfirmStop(true); return; }
              await client.post(`/admin/users/${id}/set-active/`, { is_active: !student.is_active });
              setConfirmStop(false);
              setMsg(student.is_active ? "تم إيقاف الحساب" : "تم تفعيل الحساب");
              load();
            }}>{confirmStop ? "اضغط مرة ثانية للتأكيد" : student.is_active ? "إيقاف الحساب" : "تفعيل الحساب"}</button>
          </p>
          <p>
            <button type="button" className="btn red" onClick={async () => {
              if (!confirmTrial) { setConfirmTrial(true); return; }
              await client.post(`/admin/users/${id}/cancel-trial/`);
              setConfirmTrial(false);
              setMsg("تم إيقاف المجاني");
              load();
            }}>{confirmTrial ? "اضغط مرة ثانية لإيقاف المجاني" : "إيقاف المجاني"}</button>
          </p>
          {student.has_paid_payment ? <p className="note">هذا الطالب له دفعات، فلا يمكن حذفه. استخدم الإيقاف.</p> : (
            <>
              <label>اكتب اسم الطالب للتأكيد
                <input type="text" value={deleteName} onChange={(e) => setDeleteName(e.target.value)} />
              </label>
              <button type="button" className="btn red" disabled={deleteName.trim() !== student.full_name} onClick={async () => {
                if (!confirmDelete) { setConfirmDelete(true); return; }
                try {
                  await client.post(`/admin/users/${id}/delete/`, { confirm_name: deleteName });
                  navigate("/admin/students");
                } catch (err) {
                  setBad(err.response?.data?.detail || "تعذّر الحذف");
                }
              }}>{confirmDelete ? "اضغط مرة ثانية للحذف النهائي" : "حذف الحساب"}</button>
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}
