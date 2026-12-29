"use client";

import Link from "next/link";
import { startTransition, useActionState, useState } from "react";
import { deleteAccount, saveProfile } from "@/lib/actions";
import { PAPERS } from "@/lib/profile";
import type { Profile } from "@/lib/types";
import s from "./ProfileForm.module.css";

const YES_NO: [string, string][] = [["yes", "نعم"], ["no", "لا"], ["", "لا أعرف"]];
const answer = (value: boolean | null) => (value === null ? "" : value ? "yes" : "no");

function Choice({ name, title, options, value }: { name: string; title: string; options: [string, string][]; value: string }) {
  return (
    <fieldset className={s.choice}>
      <legend>{title}</legend>
      {options.map(([key, text]) => <label key={key}><input type="radio" name={name} value={key} defaultChecked={value === key} /><span>{text}</span></label>)}
    </fieldset>
  );
}

export function ProfileForm({ profile: p }: { profile: Profile }) {
  const [saved, save, saving] = useActionState(saveProfile, undefined);
  return (
    <>
      {/* onSubmit and not action: React empties a form after its action, and what was typed would be gone after an error. */}
      <form className={s.form} onSubmit={(e) => { e.preventDefault(); const form = new FormData(e.currentTarget); startTransition(() => save(form)); }}>
        <section>
          <h2>نشاطك</h2>
          <p className={s.note}>هذه البيانات تغيّر إجابات ساري.</p>
          <Choice name="kind" title="نوع الممول" value={p.kind ?? ""} options={[["person", "فرد أو منشأة فردية"], ["company", "شركة"], ["", "لم أحدد"]]} />
          <label className={s.field}>النشاط<input name="activity" defaultValue={p.activity ?? ""} maxLength={80} placeholder="مثل: تجارة بقالة" /></label>
          <label className={s.field}>المبيعات في السنة، بالجنيه<input name="sales" inputMode="numeric" defaultValue={p.sales?.toLocaleString("en") ?? ""} maxLength={20} placeholder="مثل: 800,000" /></label>
          <Choice name="simplified" title="هل قدمت طلب الانضمام إلى النظام المبسط، قانون 6 لسنة 2025؟" value={answer(p.simplified)} options={YES_NO} />
          <Choice name="vat" title="هل أنت مسجل في ضريبة القيمة المضافة؟" value={answer(p.vat)} options={YES_NO} />
          <label className={s.use}><input type="checkbox" name="use" defaultChecked={p.use} /><span><b>استخدم بيانات نشاطي في الإجابات</b>تُرسل بيانات هذا القسم فقط مع سؤالك إلى نموذج الذكاء الاصطناعي.</span></label>
        </section>
        <section>
          <h2>مواعيدك ومستنداتك</h2>
          <p className={s.note}>تظهر لك وحدك، ولا تُرسل إلى نموذج الذكاء الاصطناعي.</p>
          <label className={s.field}>المأمورية المختصة<input name="office" defaultValue={p.office ?? ""} maxLength={80} /></label>
          <div className={s.pair}>
            <label className={s.field}>البطاقة الضريبية سارية حتى<input type="date" name="card_until" defaultValue={p.card_until ?? ""} /></label>
            <label className={s.field}>السجل التجاري ساري حتى<input type="date" name="register_until" defaultValue={p.register_until ?? ""} /></label>
          </div>
          <fieldset className={s.papers}>
            <legend>المستندات التي عندك</legend>
            <p className={s.note}>قائمة تجهيز فقط، وقد لا تحتاجها كلها. لا نطلب رفع أي صورة.</p>
            {PAPERS.map(([key, text]) => <label key={key}><input type="checkbox" name="papers" value={key} defaultChecked={p.papers.includes(key)} />{text}</label>)}
          </fieldset>
          <p className={s.note}>لا نطلب رقمك القومي، ولا رقم تسجيلك الضريبي، ولا كلمة مرور المنظومة الضريبية.</p>
        </section>
        <div className={s.save}>
          <button className="button" disabled={saving}>{saving ? "يُحفظ الآن" : "احفظ البيانات"}</button>
          <p role={saved && !saved.ok ? "alert" : "status"} data-bad={(saved && !saved.ok) || undefined}>{saving ? "" : saved?.text}</p>
        </div>
      </form>
      <DeleteAccount />
    </>
  );
}

function DeleteAccount() {
  const [open, setOpen] = useState(false);
  const [result, remove, removing] = useActionState(deleteAccount, undefined);
  if (!open) return <section className={s.danger}><Link href="/password" className="plain">غيّر كلمة المرور</Link> <button type="button" className="plain" onClick={() => setOpen(true)}>احذف حسابي وبياناتي</button></section>;
  return (
    <section className={s.danger}>
      <h2>حذف الحساب</h2>
      <p>سيُحذف حسابك وملفك وكل محادثاتك نهائيا، ولا يمكن استرجاعها.</p>
      <form action={remove}>
        <label className={s.field}>كلمة المرور<input type="password" name="password" required maxLength={72} autoComplete="current-password" /></label>
        {result && <p role="alert" data-bad>{result.text}</p>}
        <div><button className="button" disabled={removing}>احذف الحساب</button><button type="button" className="plain" disabled={removing} onClick={() => setOpen(false)}>إلغاء</button></div>
      </form>
    </section>
  );
}
