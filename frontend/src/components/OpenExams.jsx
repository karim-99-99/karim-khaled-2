import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";

const TYPE_LABEL = {
  simulator: "محاكي",
  teacher: "اختبار مدرس",
  collection: "تجميعات",
};

export default function OpenExams() {
  const [rows, setRows] = useState([]);
  const [busyId, setBusyId] = useState(null);

  async function removeExam(exam) {
    if (!window.confirm("حذف الاختبار ده؟ مش هيفضل محفوظ، وتقدر تبدأ واحد جديد بعدين.")) return;
    setBusyId(exam.id);
    try {
      await client.delete(`/exams/${exam.id}/`);
      setRows((list) => list.filter((row) => row.id !== exam.id));
    } catch (err) {
      window.alert(err.response?.data?.detail || "تعذّر الحذف");
    } finally {
      setBusyId(null);
    }
  }

  useEffect(() => {
    let cancelled = false;
    client
      .get("/exams/open/")
      .then((res) => {
        if (!cancelled) setRows(Array.isArray(res.data) ? res.data : []);
      })
      .catch(() => {
        if (!cancelled) setRows([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!rows.length) return null;

  return (
    <section className="card" style={{ marginBottom: 14, padding: 14 }}>
      <b>اختبارات لم تكتمل</b>
      <p style={{ margin: "4px 0 10px", color: "var(--text-muted)", fontSize: 13 }}>
        خرجت قبل الإنهاء. كمّل الاختبار، أو احذفه لو مش عايز تكمل.
      </p>
      {rows.map((exam) => (
        <div
          key={exam.id}
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
            padding: "8px 0",
            borderTop: "1px solid var(--border)",
          }}
        >
          <div>
            <b>{exam.title}</b>
            <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
              {TYPE_LABEL[exam.exam_type] || "اختبار"}
              {" · "}
              {exam.answered_count ?? 0} من {exam.question_count} سؤال
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, flexShrink: 0 }}>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busyId === exam.id}
              onClick={() => removeExam(exam)}
            >
              حذف
            </button>
            <Link to={`/exam/${exam.id}`} className="btn btn-primary btn-sm">
              أكمل الاختبار
            </Link>
          </div>
        </div>
      ))}
    </section>
  );
}
