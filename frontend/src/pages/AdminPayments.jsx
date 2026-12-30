import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import "./AdminStudents.css";

function riyadhMonth(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Riyadh", year: "numeric", month: "2-digit" }).format(new Date(value));
}

function countsInTotal(row) {
  return row.status === "success" && !row.is_test && row.livemode !== false && row.method !== "trial" && Number(row.amount) > 0;
}

function statusLabel(row) {
  if (row.is_test || row.livemode === false) return "تجربة";
  if (row.method === "trial" || Number(row.amount) === 0) return "تفعيل";
  if (row.status === "success") return "مدفوع";
  if (row.status === "failed") return "فشل";
  return "قيد الانتظار";
}

function when(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("ar-SA", { timeZone: "Asia/Riyadh", dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

function kindLabel(row) {
  if (row.pay_kind === "full") return "كامل";
  if (row.pay_kind === "remaining") return "الباقي";
  if (row.pay_kind === "installment") return "قسط";
  if (row.plan === "gold") return "ذهبية";
  if (row.plan === "diamond") return "ماسية";
  return row.pay_kind || row.plan || "—";
}

function methodLabel(row) {
  if (row.method === "stripe") return "Stripe";
  if (row.method === "manual") return "تحويل";
  if (row.method === "trial") return "مجاني";
  return row.method || "—";
}

export default function AdminPayments() {
  const [tab, setTab] = useState("log");
  const [rows, setRows] = useState([]);
  const [due, setDue] = useState([]);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    client.get("/admin/payments/").then((res) => {
      const data = res.data.results || res.data || [];
      setRows(Array.isArray(data) ? data : []);
      setError("");
    }).catch(() => setError("تعذر تحميل المدفوعات"));
    Promise.all([
      client.get("/admin/billing/students/"),
      client.get("/admin/students/", { params: { page: 1 } }),
      client.get("/admin/students/", { params: { page: 2 } }),
    ]).then(([bill, students, more]) => {
      const byId = Object.fromEntries([...(students.data.results || []), ...(more.data.results || [])].map((s) => [s.id, s]));
      setDue((bill.data.students || []).filter((row) => row.next_due).map((row) => ({ ...row, student: byId[row.id] })));
    }).catch(() => setDue([]));
  }, []);

  const month = riyadhMonth(new Date().toISOString());
  const monthTotal = rows.filter((row) => countsInTotal(row) && riyadhMonth(row.paid_at || row.created_at) === month)
    .reduce((sum, row) => sum + Number(row.amount), 0);
  const lateTotal = due.filter((row) => row.overdue).reduce((sum, row) => sum + Number(row.remaining || 0), 0);
  const nextTotal = due.filter((row) => !row.overdue).reduce((sum, row) => sum + Number(row.remaining || 0), 0);

  const visible = useMemo(() => rows.filter((row) => {
    const hay = `${row.student_name || ""} ${row.gateway_reference || ""}`;
    if (q && !hay.includes(q)) return false;
    if (filter === "ok") return row.status === "success" && !row.is_test;
    if (filter === "no") return row.status !== "success";
    if (filter === "test") return row.is_test;
    return true;
  }), [rows, q, filter]);

  function duplicate(row) {
    const at = new Date(row.paid_at || row.created_at).getTime();
    return rows.some((other) => other.id !== row.id && other.student === row.student && Number(other.amount) === Number(row.amount) && Math.abs(new Date(other.paid_at || other.created_at).getTime() - at) <= 10 * 60 * 1000);
  }

  function download() {
    const lines = [["التاريخ", "الطالب", "المبلغ", "الطريقة", "المرجع", "الحالة"].join(",")];
    visible.forEach((row) => {
      lines.push([row.paid_at || row.created_at, row.student_name, row.amount, row.method, row.gateway_reference, statusLabel(row)].join(","));
    });
    const blob = new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "payments.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="ad">
      <div className="ad-shell">
        <nav className="ad-rail" aria-label="أقسام لوحة المدير">
          <Link to="/admin/students">الطلاب</Link>
          <Link to="/admin/groups">المجموعات</Link>
          <Link to="/admin/panel?tab=schedule">جدول الحصص</Link>
          <Link to="/admin/lessons">فتح الدروس</Link>
          <Link to="/admin/payments" aria-current="page">المدفوعات</Link>
        </nav>
        <main>
          <h1>المدفوعات</h1>
          <div className="ad-filters">
            <span>وصل الشهر ده {monthTotal}</span>
            <span>المتأخر {lateTotal}</span>
            <span>القادم {nextTotal}</span>
            <span>عدد الدفعات {rows.length}</span>
          </div>
          {error ? <p className="bad">{error}</p> : null}
          <div className="ad-filters">
            <button type="button" aria-pressed={tab === "log"} onClick={() => setTab("log")}>السجل</button>
            <button type="button" aria-pressed={tab === "due"} onClick={() => setTab("due")}>المستحق على الطلاب</button>
          </div>
          {tab === "log" ? (
            <div>
              <div className="ad-find">
                <input type="search" aria-label="بحث" placeholder="ابحث باسم الطالب أو رقم العملية" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
                <button type="button" className="btn sec" onClick={download}>تنزيل Excel</button>
              </div>
              <div className="ad-filters">
                {[["all", "الكل"], ["ok", "مدفوع"], ["no", "فشل"], ["test", "تجربة"], ["late", "عليه قسط متأخر"]].map(([key, label]) => (
                  <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)}>{label}</button>
                ))}
              </div>
              {filter === "late" ? (
                <div>
                  {due.filter((row) => row.overdue).map((row) => (
                    <div className="lesson-row" key={`late-${row.id}`}>
                      <b>{row.student?.full_name || row.full_name || row.id}</b>
                      <small>متأخر · {row.next_due}</small>
                    </div>
                  ))}
                  {!due.some((row) => row.overdue) ? <p>لا يوجد قسط متأخر.</p> : null}
                </div>
              ) : null}
              {filter === "late" ? null : visible.slice((page - 1) * 20, page * 20).map((row) => (
                <div className="lesson-row" key={row.id}>
                  <div>
                    <b>{row.student_name}</b>
                    <small>{when(row.paid_at || row.created_at)} · {row.installment_label || kindLabel(row)} · {row.amount}</small>
                    <small>{methodLabel(row)} · {row.gateway_reference || "—"}</small>
                    {duplicate(row) ? <small>قد تكون مكررة</small> : null}
                  </div>
                  <span>{statusLabel(row)}</span>
                </div>
              ))}
              <p className="note">دفعات التجربة والتي لم تكتمل لا تدخل في المجموع.</p>
              {filter === "late" ? null : (
                <div className="ad-find">
                  <button type="button" className="btn sec" disabled={page <= 1} onClick={() => setPage(page - 1)}>السابق</button>
                  <span>صفحة {page} · المعروض {Math.min(visible.length, page * 20)} من {visible.length}</span>
                  <button type="button" className="btn sec" disabled={page * 20 >= visible.length} onClick={() => setPage(page + 1)}>التالي</button>
                </div>
              )}
            </div>
          ) : (
            <div>
              {due.map((row) => (
                <div className="lesson-row" key={row.id}>
                  <div>
                    <b>{row.full_name || row.student?.full_name || row.id}</b>
                    <small>{row.overdue ? "متأخر" : "قادم"} · {row.next_due} · {row.remaining}</small>
                  </div>
                  {row.student?.phone ? (
                    <a className="btn sec" target="_blank" rel="noopener" href={`https://wa.me/${String(row.student.phone).replace(/\D/g, "")}`}>تذكير واتساب</a>
                  ) : null}
                </div>
              ))}
              {!due.length ? <p>لا يوجد مستحق.</p> : null}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
