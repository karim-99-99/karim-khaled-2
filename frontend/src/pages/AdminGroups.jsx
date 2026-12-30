import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import client from "../api/client";
import "./AdminStudents.css";

const SUBJECTS = ["رياضيات", "فيزياء", "كيمياء", "أحياء"];

function Rail() {
  return (
    <nav className="ad-rail" aria-label="أقسام لوحة المدير">
      <Link to="/admin/students">الطلاب</Link>
      <Link to="/admin/groups" aria-current="page">المجموعات</Link>
      <Link to="/admin/panel?tab=schedule">جدول الحصص</Link>
      <Link to="/admin/lessons">فتح الدروس</Link>
    </nav>
  );
}

export default function AdminGroups() {
  const { groupId } = useParams();
  return (
    <div className="ad">
      <div className="ad-shell">
        <Rail />
        <main>{groupId ? <GroupDetail id={groupId} /> : <GroupList />}</main>
      </div>
    </div>
  );
}

function GroupList() {
  const [groups, setGroups] = useState([]);
  const [free, setFree] = useState([]);
  const [name, setName] = useState("");
  const [msg, setMsg] = useState("");
  const [bad, setBad] = useState("");

  function load() {
    client.get("/admin/groups/").then((res) => setGroups(res.data.results || res.data || []));
    client.get("/admin/groups/ungrouped/").then((res) => setFree(res.data.students || []));
  }
  useEffect(() => { load(); }, []);

  async function create() {
    try {
      await client.post("/admin/groups/", { name });
      setName("");
      setMsg("تم إنشاء المجموعة");
      load();
    } catch (err) {
      setBad(err.response?.data?.name?.[0] || err.response?.data?.detail || "تعذّر الإنشاء");
    }
  }

  async function distribute() {
    const res = await client.post("/admin/groups/distribute/");
    setMsg(res.data.detail);
    load();
  }

  return (
    <div>
      <h1>المجموعات</h1>
      <div className="ad-find">
        <input type="text" aria-label="اسم المجموعة" placeholder="اسم المجموعة" value={name} onChange={(e) => setName(e.target.value)} />
        <button type="button" className="btn" onClick={create}>مجموعة جديدة</button>
      </div>
      {free.length ? (
        <div className="al" style={{ marginBottom: 12 }}>
          <b>{free.length} بدون مجموعة:</b> {free.map((s) => s.full_name).join("، ")}
          <div><button type="button" className="btn" onClick={distribute}>توزيعهم على المجموعات</button></div>
        </div>
      ) : null}
      {msg ? <p className="ok">{msg}</p> : null}
      {bad ? <p className="bad">{bad}</p> : null}
      {groups.map((group) => {
        const solo = false;
        const missing = SUBJECTS.filter((name) => !(group.teachers || []).some((t) => t.subject_name === name));
        return (
          <section className="lesson-row" key={group.id} style={{ alignItems: "flex-start", flexDirection: "column" }}>
            <div>
              <b>{group.name}</b>
              <small>{solo ? "طالب فردي" : `${group.student_count} من 10`}</small>
              {SUBJECTS.map((subject) => {
                const teacher = (group.teachers || []).find((t) => t.subject_name === subject);
                return <small key={subject} style={{ color: teacher ? undefined : "#b91c1c" }}>{subject}: {teacher ? teacher.full_name : "بدون مدرس"}</small>;
              })}
              <small>{group.next_session ? `الحصة القادمة: ${group.next_session.subject_name}` : "لا توجد حصص قادمة"}</small>
              {missing.length ? <small style={{ color: "#b91c1c" }}>{missing.length} مواد بدون مدرس</small> : null}
            </div>
            <Link className="btn" to={`/admin/groups/${group.id}`}>إدارة</Link>
          </section>
        );
      })}
    </div>
  );
}

function GroupDetail({ id }) {
  const navigate = useNavigate();
  const [group, setGroup] = useState(null);
  const [groups, setGroups] = useState([]);
  const [students, setStudents] = useState([]);
  const [free, setFree] = useState([]);
  const [teachers, setTeachers] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [picked, setPicked] = useState([]);
  const [msg, setMsg] = useState("");
  const [bad, setBad] = useState("");

  function load() {
    client.get(`/admin/groups/${id}/`).then((res) => setGroup(res.data));
    client.get("/admin/groups/").then((res) => setGroups(res.data.results || res.data || []));
    client.get(`/admin/groups/${id}/students/`).then((res) => setStudents(res.data || []));
    client.get("/admin/groups/ungrouped/").then((res) => setFree(res.data.students || []));
    client.get("/admin/teachers/").then((res) => setTeachers(res.data.results || res.data || []));
    client.get("/subjects/").then((res) => setSubjects(res.data.results || res.data || []));
  }
  useEffect(() => { load(); }, [id]);

  async function move(studentId, targetId) {
    try {
      await client.post(`/admin/groups/${id}/students/${studentId}/move/`, { target_group_id: Number(targetId) });
      setMsg("تم نقل الطالب");
      setBad("");
      load();
    } catch (err) {
      setBad(err.response?.data?.detail || "تعذّر النقل");
    }
  }

  async function addPicked() {
    try {
      await client.post("/admin/students/assign/", { group_id: Number(id), student_ids: picked });
      setMsg("تمت إضافة الطلاب");
      setPicked([]);
      load();
    } catch (err) {
      setBad(err.response?.data?.detail || "تعذّرت الإضافة");
    }
  }

  async function setTeacher(subjectId, teacherId, moveFuture) {
    try {
      await client.post(`/admin/groups/${id}/teachers/`, {
        teacher_id: Number(teacherId),
        subject: Number(subjectId),
        replace_existing: true,
        move_future: moveFuture,
      });
      setMsg("تم حفظ المدرس");
      load();
    } catch (err) {
      const body = err.response?.data || {};
      if (body.code === "future_sessions") {
        const move = window.confirm(`${body.detail}\n\nموافق: انقل الحصص الجاية للمدرس الجديد لو فاضي.\nإلغاء: تبقى مع السابق.`);
        await setTeacher(subjectId, teacherId, move);
        return;
      }
      setBad(body.detail || "تعذّر حفظ المدرس");
    }
  }

  if (!group) return <p>جارٍ التحميل…</p>;
  const solo = false;
  const room = 10 - group.student_count;

  return (
    <div>
      <button type="button" className="btn sec" onClick={() => navigate("/admin/groups")}>كل المجموعات</button>
      <h1>{group.name}</h1>
      <p className="note">{solo ? "طالب فردي" : `${group.student_count} من 10`}</p>
      {msg ? <p className="ok">{msg}</p> : null}
      {bad ? <p className="bad">{bad}</p> : null}
      <h2>المدرسون</h2>
      {subjects.map((subject) => {
        const current = (group.teachers || []).find((t) => String(t.subject) === String(subject.id));
        const options = teachers.filter((t) => String(t.taught_subject) === String(subject.id) || (t.subjects || []).includes(subject.id));
        return (
          <label key={subject.id}>{subject.name}
            <select
              value={current?.teacher_id || ""}
              onChange={(e) => e.target.value && setTeacher(subject.id, e.target.value)}
            >
              <option value="">بدون مدرس</option>
              {(options.length ? options : teachers).map((t) => <option key={t.id} value={t.id}>{t.full_name}</option>)}
            </select>
          </label>
        );
      })}
      <h2>الطلاب</h2>
      {students.map((row) => {
        const studentId = row.student_id || row.student?.id || row.id;
        const label = row.full_name || row.student_name || row.student?.full_name;
        return (
          <div className="lesson-row" key={studentId}>
            <div><b>{label}</b></div>
            {solo ? null : (
              <select aria-label={`نقل ${label}`} defaultValue="" onChange={(e) => e.target.value && move(studentId, e.target.value)}>
                <option value="">نقل إلى</option>
                {groups.filter((g) => String(g.id) !== String(id)).map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
            )}
            {solo ? null : <button type="button" className="btn sec" onClick={async () => { await client.delete(`/admin/groups/${id}/students/${studentId}/`); setMsg("تمت إزالة الطالب"); load(); }}>إزالة</button>}
          </div>
        );
      })}
      {!solo && room > 0 ? (
        <div>
          <h3>إضافة طلاب</h3>
          {free.map((s) => (
            <label key={s.id} className="lesson-row">
              <input type="checkbox" checked={picked.includes(s.id)} onChange={(e) => setPicked((cur) => e.target.checked ? [...cur, s.id] : cur.filter((x) => x !== s.id))} />
              <span>{s.full_name}</span>
            </label>
          ))}
          <button type="button" className="btn" disabled={!picked.length} onClick={addPicked}>إضافة المختارين</button>
        </div>
      ) : null}
      {!solo && group.student_count === 0 ? (
        <button type="button" className="btn red" onClick={async () => { await client.delete(`/admin/groups/${id}/`); navigate("/admin/groups"); }}>حذف المجموعة</button>
      ) : null}
      {!solo && group.student_count > 0 ? <p className="note">لحذف المجموعة، انقل طلابها أولًا.</p> : null}
    </div>
  );
}
