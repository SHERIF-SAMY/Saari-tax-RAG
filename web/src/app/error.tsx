"use client";

export default function Problem() {
  return (
    <main className="notice">
      <h1>الخدمة غير متاحة الآن</h1>
      <p>لم نستطع الوصول إلى ساري. حاول بعد قليل.</p>
      <button className="button" onClick={() => location.reload()}>حاول مرة أخرى</button>
    </main>
  );
}
