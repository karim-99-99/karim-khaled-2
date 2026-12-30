import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import "./AdminStudents.css";

const FLAGS = [
  ["", "الكل"],
  ["unrated", "لم تُقيّم"],
  ["teacher_late", "مدرس متأخر"],
  ["student_late", "طالب متأخر"],
  ["absent", "فيها غياب"],
];

export default function AdminFollow() {
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [flag, setFlag] = useState("");
  const [open, setOpen] = useState(null);
  const [history, setHistory] = useState(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [group, setGroup] = useState("");
  const [teacher, setTeacher] = useState("");
  const [groups, setGroups] = useState([]);
  const [teachers, setTeachers] = useState([]);

  function load(nextPage = page, nextFlag = flag, nextGroup = group, nextTeacher = teacher) {
    client.get("/admin/follow/", { params: { page: nextPage, flag: nextFlag, group: nextGroup, teacher: nextTeacher } }).then((res) => {
      setRows(res.data.results || []);
      setCount(res.data.count || 0);
      setError("");
    }).catch(() => setError("تعذر تحميل المتابعة"));
  }

  useEffect(() => {
    client.get("/admin/groups/").then((res) => setGroups(res.data.results || res.data || [])).catch(() => setGroups([]));
    client.get("/admin/teachers/").then((res) => setTeachers(res.data.results || res.data || [])).catch(() => setTeachers([]));
  }, []);

  useEffect(() => { load(1, flag, group, teacher); setPage(1); }, [flag, group, teacher]);

  async function openSession(id) {
    const res = await client.get(`/admin/follow/${id}/`);
    setOpen(res.data);
    setHistory(null);
  }

  async function openStudent(id) {
    const res = await client.get(`/admin/follow/students/${id}/`);
    setHistory(res.data);
  }

  async function remind(id) {
    try {
      await client.post(`/admin/follow/${id}/remind/`);
      setNote("اتبعت التذكير");
    } catch (err) {
      setNote(err.response?.data?.detail || "التذكير ما اتبعتش");
    }
  }

  return (
    <div className="ad">
      <div className="ad-shell">
        <nav className="ad-rail" aria-label="أقسام لوحة المدير">
          <Link to="/admin/students">الطلاب</Link>
          <Link to="/admin/follow" aria-current="page">المتابعة</Link>
          <Link to="/admin/groups">المجموعات</Link>
          <Link to="/admin/lessons">فتح الدروس</Link>
          <Link to="/admin/payments">المدفوعات</Link>
        </nav>
        <main>
          <h1>المتابعة</h1>
          {error ? <p className="bad">{error}</p> : null}
          {note ? <p className="ok">{note}</p> : null}
          <div className="ad-filters">
            {FLAGS.map(([key, label]) => (
              <button key={key || "all"} type="button" aria-pressed={flag === key} onClick={() => setFlag(key)}>{label}</button>
            ))}
          </div>
          <div className="ad-find">
            <select aria-label="المجموعة" value={group} onChange={(e) => setGroup(e.target.value)}>
              <option value="">كل المجموعات</option>
              {groups.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
            </select>
            <select aria-label="المدرس" value={teacher} onChange={(e) => setTeacher(e.target.value)}>
              <option value="">كل المدرسين</option>
              {teachers.map((row) => <option key={row.id} value={row.id}>{row.full_name || row.name}</option>)}
            </select>
          </div>
          <p>عدد الحصص {count}</p>
          {rows.map((row) => (
            <div className="lesson-row" key={row.id}>
              <button type="button" className="btn sec" onClick={() => openSession(row.id)}>
                {row.subject} · {row.lesson || "حصة"}
              </button>
              <div>
                <small>{row.group} · {row.teacher}</small>
                <small>المدرس دخل {row.teacher_joined_label} · {row.teacher_lateness}</small>
                <small>القفل {row.ended_label} · حضر {row.present} من {row.roster} · التقييم {row.rating_avg ?? "—"}</small>
              </div>
              {row.unrated ? <button type="button" className="btn" onClick={() => remind(row.id)}>تذكير المدرس</button> : null}
            </div>
          ))}
          <div className="ad-filters">
            <button type="button" disabled={page <= 1} onClick={() => { const next = page - 1; setPage(next); load(next); }}>السابق</button>
            <button type="button" disabled={page * 20 >= count} onClick={() => { const next = page + 1; setPage(next); load(next); }}>التالي</button>
          </div>
          {open ? (
            <section className="ad-file">
              <h2>{open.subject} · {open.lesson}</h2>
              <p>المدرس دخل {open.teacher_joined_label} · {open.teacher_lateness}. القفل {open.ended_label}.</p>
              {(open.students || []).map((student) => (
                <div className="lesson-row" key={student.id}>
                  <button type="button" className="btn sec" onClick={() => openStudent(student.id)}>{student.full_name}</button>
                  <small>دخل {student.joined_label} · {student.state} · تقييم {student.stars || "—"}</small>
                </div>
              ))}
            </section>
          ) : null}
          {history ? (
            <section className="ad-file">
              <h2>{history.full_name}</h2>
              {(history.sessions || []).map((row) => (
                <p key={row.session_id}>{row.subject} · {row.lesson} · دخل {row.joined_label} · {row.state}</p>
              ))}
            </section>
          ) : null}
        </main>
      </div>
    </div>
  );
}
