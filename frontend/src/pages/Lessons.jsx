import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { canEditSubject } from "../auth/teacherScope";
import client from "../api/client";
import { lockSubjectTheme, subjectClass } from "../theme/subjects";
import useSubjectSkin from "../theme/useSubjectSkin";
import HeaderLogo from "../components/HeaderLogo";
import "../styles/foundation-exact.css";

export default function Lessons() {
  const { subjectId } = useParams();
  const { user } = useAuth();
  const { subjectName, theme, skin, key: subjectKey } = useSubjectSkin(subjectId);

  useEffect(() => {
    if (subjectKey) lockSubjectTheme(subjectKey);
  }, [subjectKey]);
  const [lessons, setLessons] = useState([]);
  const [msg, setMsg] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [renameId, setRenameId] = useState(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [busy, setBusy] = useState(false);

  const canEdit = canEditSubject(user, subjectId);
  const firstLessonOnly =
    user?.role === "student" &&
    (Boolean(user?.billing?.first_lesson_only) || !user?.has_active_subscription);
  const freeTier = firstLessonOnly;

  function load() {
    client.get(`/subjects/${subjectId}/lessons/`).then((res) => {
      const rows = res.data.results || res.data || [];
      setLessons(
        [...rows].sort((a, b) => (a.order_number || 0) - (b.order_number || 0) || a.id - b.id)
      );
    });
  }

  useEffect(load, [subjectId]);

  async function createLesson() {
    if (!newTitle.trim()) return;
    setBusy(true);
    setMsg("");
    try {
      await client.post("/lessons/", {
        subject: Number(subjectId),
        title: newTitle.trim(),
        order_number: lessons.length + 1,
      });
      setNewTitle("");
      setShowAdd(false);
      setMsg("تم إنشاء الدرس ✓ — ادخل لإضافة عناوين فرعية (حصص)");
      load();
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر إنشاء الدرس");
    } finally {
      setBusy(false);
    }
  }

  async function saveRename(id) {
    if (!renameTitle.trim()) return;
    setBusy(true);
    setMsg("");
    try {
      await client.patch(`/lessons/${id}/`, { title: renameTitle.trim() });
      setRenameId(null);
      setMsg("تم تعديل اسم الدرس ✓");
      load();
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر التعديل");
    } finally {
      setBusy(false);
    }
  }

  async function deleteLesson(id, title) {
    if (!confirm(`حذف الدرس «${title}»؟ لا يمكن التراجع.`)) return;
    setBusy(true);
    setMsg("");
    try {
      await client.delete(`/lessons/${id}/`);
      setMsg("تم حذف الدرس");
      load();
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر الحذف");
    } finally {
      setBusy(false);
    }
  }

  async function moveLesson(id, dir) {
    const idx = lessons.findIndex((l) => l.id === id);
    if (idx < 0) return;
    const j = dir === "up" ? idx - 1 : idx + 1;
    if (j < 0 || j >= lessons.length) return;
    const next = [...lessons];
    const tmp = next[idx];
    next[idx] = next[j];
    next[j] = tmp;
    setLessons(next);
    setBusy(true);
    setMsg("");
    try {
      await client.post("/lessons/reorder/", {
        subject: Number(subjectId),
        ordered_ids: next.map((l) => l.id),
      });
      setMsg("تم تحديث الترتيب ✓");
      load();
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر تغيير الترتيب");
      load();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`foundation-exact ${subjectClass(subjectKey)}`} style={skin}>
      <div className="topbar">
        <div className="crumb">
          دورات <i>‹</i> {subjectName} <i>‹</i> <b>تأسيس</b>
        </div>
        <div className="backs">
          <Link className="back" to={`/courses/${subjectId}`}>→ العودة للدورات</Link>
          <Link className="back" to="/courses">كل المواد</Link>
        </div>
      </div>

      <div className="hero lessons-head">
        <div className="lg"><HeaderLogo src={theme?.logo || ""} name={subjectName} /></div>
        <span className="sep" />
        <div className="mid">
          <small>{subjectName}</small>
          <h1>تأسيس — الدروس</h1>
        </div>
        <div className="qn">
          <strong>{lessons.length || 0}</strong>
          <span>درس</span>
        </div>
      </div>

      {canEdit && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
          <button type="button" className="btn btn-primary" onClick={() => setShowAdd((v) => !v)}>
            {showAdd ? "إلغاء" : "+ درس جديد"}
          </button>
        </div>
      )}

      {freeTier && (
        <div className="banner" style={{ marginBottom: 16 }}>
          {user?.billing?.trial_active || user?.billing?.first_lesson_only
            ? "خلال الأسبوع المجاني: أول درس في كل مادة فقط (فيديوهات والمادة التعليمية)."
            : "الحصة الأولى مفتوحة بالكامل: التأسيس والواجب. باقي الحصص تحتاج تفعيل الحساب."}
        </div>
      )}
      {msg && <div className="banner" style={{ marginBottom: 12 }}>{msg}</div>}

      {canEdit && showAdd && (
        <div className="card" style={{ padding: 16, marginBottom: 16, display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input
            className="form-control"
            style={{ flex: 1, minWidth: 200 }}
            placeholder="عنوان الدرس الجديد"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
          />
          <button type="button" className="btn btn-primary" disabled={busy} onClick={createLesson}>
            حفظ الدرس
          </button>
        </div>
      )}

      <div className="grid">
        {lessons.map((l) => {
          const locked = l.is_locked && !canEdit;
          const scheduleLocked = !canEdit && Boolean(l.schedule_locked || l.is_schedule_locked);
          const scheduleLabel = l.lock_label || l.opens_label || "";
          const renaming = renameId === l.id;
          return (
            <div
              key={l.id}
              className={`ls${scheduleLocked ? " locked" : ""}`}
              style={{ opacity: scheduleLocked ? undefined : locked ? 0.65 : 1 }}
            >
              <span className="n">{l.order_number}</span>
              {renaming ? (
                <>
                  <input
                    className="form-control"
                    style={{ flex: 1 }}
                    value={renameTitle}
                    onChange={(e) => setRenameTitle(e.target.value)}
                  />
                  <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => saveRename(l.id)}>حفظ</button>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setRenameId(null)}>إلغاء</button>
                </>
              ) : (
                <>
                  {scheduleLocked ? (
                    <b style={{ opacity: 0.55 }}>
                      {l.title}
                      <small> 🔒 {scheduleLabel || "مغلق"}</small>
                    </b>
                  ) : locked ? (
                    <b>{l.title}</b>
                  ) : (
                    <Link to={`/lessons/${l.id}`} className="ls-title">
                      <b>{l.title}</b>
                    </Link>
                  )}
                  {freeTier && (l.is_free_preview || l.order_number === 1) ? (
                    <span className="badge badge-active">مجاني</span>
                  ) : locked ? (
                    <span className="badge badge-expired">يتطلب تفعيل</span>
                  ) : null}
                  {canEdit && (
                    <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                      <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => moveLesson(l.id, "up")}>↑</button>
                      <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => moveLesson(l.id, "down")}>↓</button>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setRenameId(l.id); setRenameTitle(l.title); }}>تعديل</button>
                      <button type="button" className="btn btn-ghost btn-sm" style={{ color: "var(--error)" }} disabled={busy} onClick={() => deleteLesson(l.id, l.title)}>حذف</button>
                    </div>
                  )}
                  {scheduleLocked ? (
                    <span className="ar" aria-hidden="true">🔒</span>
                  ) : !locked ? (
                    <Link to={`/lessons/${l.id}`} className="ar" aria-label="ادخل">←</Link>
                  ) : (
                    <span className="ar" style={{ opacity: 0.4 }}>←</span>
                  )}
                </>
              )}
            </div>
          );
        })}
      </div>

      {!lessons.length && (
        <p style={{ color: "var(--text-muted)", marginTop: 16 }}>
          لا توجد دروس.{canEdit ? " اضغط «درس جديد» للبدء." : ""}
        </p>
      )}
    </div>
  );
}
