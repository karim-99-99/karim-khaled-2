import { useEffect, useState } from "react";
import client from "../api/client";

export function PaymentPlanTab() {
  const [plan, setPlan] = useState(null);
  const [form, setForm] = useState(null);
  const [preview, setPreview] = useState(null);
  const [msg, setMsg] = useState("");

  function load() {
    client.get("/admin/payment-plan/").then((res) => {
      setPlan(res.data.plan);
      setForm({
        installment_count: res.data.plan.installment_count,
        later_due_dates: (res.data.plan.later_due_dates || []).join(","),
        discount_percent: res.data.plan.discount_percent,
        season_end: res.data.plan.season_end,
        gold_price: res.data.plan.gold_price,
        biology_price: res.data.plan.biology_price,
        four_subject_price: res.data.plan.four_subject_price,
      });
    });
  }
  useEffect(() => {
    load();
  }, []);

  async function save(previewOnly) {
    setMsg("");
    const body = {
      ...form,
      installment_count: Number(form.installment_count),
      later_due_dates: form.later_due_dates.split(",").map((s) => s.trim()).filter(Boolean),
      preview: previewOnly || undefined,
    };
    try {
      const { data } = await client.post("/admin/payment-plan/", body);
      if (previewOnly) setPreview(data.preview);
      else {
        setMsg(`اتحفظت النسخة ${data.plan.version}`);
        load();
      }
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر الحفظ");
    }
  }

  if (!form) return <div className="spinner">جاري التحميل…</div>;
  return (
    <div className="card" style={{ padding: 20 }}>
      <h2>خطة الدفع</h2>
      <p>النسخة الحالية: {plan?.version}</p>
      {[
        ["installment_count", "عدد الدفعات"],
        ["later_due_dates", "مواعيد الدفعات التالية"],
        ["discount_percent", "نسبة الخصم"],
        ["season_end", "نهاية الاشتراك"],
        ["gold_price", "سعر المادة"],
        ["biology_price", "سعر الأحياء"],
        ["four_subject_price", "سعر المواد الأربع"],
      ].map(([key, label]) => (
        <label key={key} style={{ display: "block", marginBottom: 8 }}>
          {label}
          <input
            value={form[key]}
            onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            style={{ display: "block", width: "100%", minHeight: 40 }}
          />
        </label>
      ))}
      <button type="button" className="btn btn-secondary" onClick={() => save(true)}>
        معاينة قبل الحفظ
      </button>{" "}
      <button type="button" className="btn btn-primary" onClick={() => save(false)}>
        حفظ خطة جديدة
      </button>
      {preview ? (
        <p>
          الطالب الجديد يدفع {preview.installments?.join(" + ")} أو {preview.full_price} مرة واحدة
        </p>
      ) : null}
      {msg ? <p>{msg}</p> : null}
    </div>
  );
}

export function BillingFollowTab() {
  const [rows, setRows] = useState([]);
  const [filter, setFilter] = useState("");
  const [studentId, setStudentId] = useState("");
  const [reference, setReference] = useState("");
  const [subjects, setSubjects] = useState("math,biology");
  const [msg, setMsg] = useState("");

  function load() {
    client.get("/admin/billing/students/", { params: filter ? { filter } : {} }).then((res) => {
      setRows(res.data.students || []);
    });
  }
  useEffect(() => {
    load();
  }, [filter]);

  async function record() {
    setMsg("");
    try {
      const { data } = await client.post(`/admin/users/${studentId}/billing/record-payment/`, {
        pay_kind: "installment",
        method: "transfer",
        reference,
        confirmed: true,
      });
      setMsg(data.access_message || "تم التسجيل");
      load();
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر التسجيل");
    }
  }

  async function diamond() {
    setMsg("");
    try {
      const { data } = await client.post(`/admin/users/${studentId}/billing/diamond/`, {
        subjects: subjects.split(",").map((s) => s.trim()),
        deduct_paid: true,
      });
      setMsg(`الخطة ${data.price} · بعد الخصم ${data.full_price}`);
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر الإرسال");
    }
  }

  async function postpone() {
    setMsg("");
    try {
      const { data } = await client.post(`/admin/users/${studentId}/billing/postpone/`, {
        number: 2,
        days: 14,
        shift_later: true,
        reason: "تأجيل من لوحة المدير",
      });
      setMsg(JSON.stringify(data.moved));
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر التأجيل");
    }
  }

  return (
    <div>
      <div className="filter-row">
        {[
          ["", "الكل"],
          ["late", "متأخر"],
          ["diamond", "الماسية"],
          ["unpaid", "لم يدفع"],
        ].map(([v, t]) => (
          <span key={v || "all"} className={`chip ${filter === v ? "active" : ""}`} onClick={() => setFilter(v)}>
            {t}
          </span>
        ))}
      </div>
      <div className="card" style={{ padding: 16, marginBottom: 16 }}>
        <label>
          رقم الطالب
          <input value={studentId} onChange={(e) => setStudentId(e.target.value)} />
        </label>
        <label>
          رقم العملية
          <input value={reference} onChange={(e) => setReference(e.target.value)} />
        </label>
        <label>
          مواد الماسية
          <input value={subjects} onChange={(e) => setSubjects(e.target.value)} />
        </label>
        <button type="button" className="btn btn-primary" onClick={record}>
          تسجيل دفعة
        </button>{" "}
        <button type="button" className="btn btn-secondary" onClick={diamond}>
          إرسال الخطة للطالب
        </button>{" "}
        <button
          type="button"
          className="btn btn-secondary"
          onClick={async () => {
            setMsg("");
            try {
              const { data } = await client.post(`/admin/users/${studentId}/billing/record-payment/`, {
                plan: "diamond",
                pay_kind: "installment",
                method: "transfer",
                reference,
                confirmed: true,
              });
              setMsg(data.access_message || "تم تسجيل دفعة الماسية");
              load();
            } catch (e) {
              setMsg(e.response?.data?.detail || "تعذّر تسجيل دفعة الماسية");
            }
          }}
        >
          تسجيل دفعة الماسية
        </button>{" "}
        <button type="button" className="btn btn-secondary" onClick={postpone}>
          تأجيل القسط الثاني أسبوعين
        </button>
        {msg ? <p>{msg}</p> : null}
      </div>
      <table style={{ width: "100%" }}>
        <thead>
          <tr>
            <th>الطالب</th>
            <th>الخطة</th>
            <th>المدفوع</th>
            <th>المتبقي</th>
            <th>القسط الجاي</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td>{row.id}</td>
              <td>{row.plan}</td>
              <td>{row.paid}</td>
              <td>{row.remaining}</td>
              <td>{row.next_due || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
