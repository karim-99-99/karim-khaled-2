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
        خرجت قبل الإنهاء. أكمل الاختبار حتى تُسجَّل نتيجتك.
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
          <Link to={`/exam/${exam.id}`} className="btn btn-primary btn-sm">
            أكمل الاختبار
          </Link>
        </div>
      ))}
    </section>
  );
}
