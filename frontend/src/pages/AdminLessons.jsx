import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import "./AdminStudents.css";

export default function AdminLessons() {
  const [mode, setMode] = useState("student");
  const [q, setQ] = useState("");
  const [students, setStudents] = useState([]);
  const [groups, setGroups] = useState([]);
  const [studentId, setStudentId] = useState("");
  const [groupId, setGroupId] = useState("");
  const [subjects, setSubjects] = useState([]);
  const [subjectId, setSubjectId] = useState("");
  const [lessons, setLessons] = useState([]);
  const [rows, setRows] = useState([]);
  const [msg, setMsg] = useState("");
  const [bad, setBad] = useState("");

  function loadRows() {
    client.get("/admin/lesson-unlocks/").then((res) => setRows(res.data.results || []));
  }

  useEffect(() => {
    client.get("/subjects/").then((res) => setSubjects(res.data.results || res.data || []));
    client.get("/admin/groups/").then((res) => setGroups(res.data.results || res.data || []));
    loadRows();
  }, []);

  useEffect(() => {
    if (!q.trim()) {
      setStudents([]);
      return undefined;
    }
    const handle = setTimeout(() => {
      client.get("/admin/students/", { params: { q } }).then((res) => setStudents(res.data.results || []));
    }, 200);
    return () => clearTimeout(handle);
  }, [q]);

  useEffect(() => {
    if (!subjectId || (mode === "student" && !studentId) || (mode === "group" && !groupId)) {
      setLessons([]);
      return undefined;
    }
    const params = mode === "student" ? { student_id: studentId, subject_id: subjectId } : { group_id: groupId, subject_id: subjectId };
    client.get("/admin/lesson-board/", { params }).then((res) => setLessons(res.data.lessons || [])).catch((err) => {
      setLessons([]);
      setBad(err.response?.data?.detail || "تعذّر تحميل الدروس");
    });
  }, [mode, studentId, groupId, subjectId]);

  async function openLesson(lessonId) {
    setBad("");
    try {
      const payload = mode === "student"
        ? { student_id: Number(studentId), lesson_id: lessonId }
        : { group_id: Number(groupId), lesson_id: lessonId };
      const res = await client.post("/admin/lesson-unlocks/", payload);
      setMsg(res.data.detail || "تم فتح الدرس");
      loadRows();
      const params = mode === "student" ? { student_id: studentId, subject_id: subjectId } : { group_id: groupId, subject_id: subjectId };
      const board = await client.get("/admin/lesson-board/", { params });
      setLessons(board.data.lessons || []);
    } catch (err) {
      setBad(err.response?.data?.detail || "تعذّر فتح الدرس");
    }
  }

  async function lockLesson(row) {
    await client.delete("/admin/lesson-unlocks/", { params: { id: row.id } });
    setMsg("تم قفل الدرس");
    loadRows();
  }

  return (
    <div className="ad">
      <div className="ad-shell">
        <nav className="ad-rail" aria-label="أقسام لوحة المدير">
          <Link to="/admin/students">الطلاب</Link>
          <Link to="/admin/groups">المجموعات</Link>
          <Link to="/admin/lessons" aria-current="page">فتح الدروس</Link>
          <Link to="/admin/panel?tab=parent-reports">تقارير الأولياء</Link>
          <Link to="/admin/panel?tab=schedule">جدول الحصص</Link>
        </nav>
        <main>
          <h1>فتح الدروس</h1>
          <div className="ad-filters">
            <button type="button" aria-pressed={mode === "student"} onClick={() => setMode("student")}>طالب</button>
            <button type="button" aria-pressed={mode === "group"} onClick={() => setMode("group")}>مجموعة كاملة</button>
          </div>
          {mode === "student" ? (
            <div className="ad-find">
              <input type="search" aria-label="بحث" placeholder="اكتب جزء من اسم الطالب" value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
          ) : (
            <label>المجموعة
              <select value={groupId} onChange={(e) => setGroupId(e.target.value)}>
                <option value="">اختر المجموعة</option>
                {groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
            </label>
          )}
          {mode === "student" ? students.map((row) => (
            <button key={row.id} type="button" className="btn sec" onClick={() => setStudentId(String(row.id))}>{row.full_name}</button>
          )) : null}
          <label>المادة
            <select value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
              <option value="">اختر المادة</option>
              {subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          {msg ? <p className="ok">{msg}</p> : null}
          {bad ? <p className="bad">{bad}</p> : null}
          {lessons.map((lesson) => (
            <div className="lesson-row" key={lesson.id}>
              <div>
                <b>{lesson.order_number}. {lesson.title}</b>
                <small>{lesson.state}</small>
              </div>
              {lesson.open ? <span>مفتوح</span> : (
                <button type="button" className="btn" onClick={() => openLesson(lesson.id)}>فتح الدرس</button>
              )}
            </div>
          ))}
          <h2>دروس فُتحت قبل موعدها</h2>
          {rows.map((row) => (
            <div className="lesson-row" key={row.id}>
              <div>
                <b>{row.student_name}</b>
                <small>{row.subject_name} · {row.lesson_title} · {row.unlocked_by} · {new Date(row.created_at).toLocaleString("ar-SA", { timeZone: "Asia/Riyadh" })}</small>
              </div>
              <button type="button" className="btn sec" onClick={() => lockLesson(row)}>قفل</button>
            </div>
          ))}
        </main>
      </div>
    </div>
  );
}
