"use client";

import Link from "next/link";
import { startTransition, useActionState, useState } from "react";
import { changePassword, logout } from "@/lib/actions";
import { LawGraph } from "./LawGraph";
import { Logo, Robot } from "./Saari";
import s from "./AuthForm.module.css";

/** first: the password came from the admin, and nothing else opens before it is changed. */
export function PasswordForm({ name, first }: { name: string; first: boolean }) {
  const [error, action, pending] = useActionState(changePassword, undefined);
  const [shown, setShown] = useState(false);
  const [typing, setTyping] = useState(false);
  const field = (label: string, key: string, complete: string) => (
    <label className={s.field}>
      {label}
      <input name={key} type={shown ? "text" : "password"} autoComplete={complete} required minLength={key === "password" ? undefined : 8} onFocus={() => setTyping(true)} onBlur={() => setTyping(false)} dir="ltr" />
    </label>
  );
  return (
    <div className={s.page}>
      <LawGraph className={s.graph} />
      <header className={s.bar}>
        <Logo light size={52} />
        {!first && <Link href="/chat">المحادثات</Link>}
      </header>
      <main className={s.main}>
        <div className={s.peek}><Robot mood={typing && !shown ? "shy" : "calm"} box="0 0 200 160" /></div>
        <form className={s.card} onSubmit={(e) => { e.preventDefault(); const form = new FormData(e.currentTarget); startTransition(() => action(form)); }}>
          <h1>{first ? "اختر كلمة مرورك" : "غيّر كلمة المرور"}</h1>
          {first && <p>أهلا <bdi>{name}</bdi>. الكلمة التي وصلتك مؤقتة. اختر كلمة لا يعرفها غيرك لتبدأ العمل.</p>}
          {error && <p role="alert" className={s.error}>{error}</p>}
          <input type="hidden" name="username" autoComplete="username" value={name} readOnly />
          {field(first ? "الكلمة المؤقتة" : "كلمة المرور الحالية", "password", "current-password")}
          {field("كلمة المرور الجديدة", "new", "new-password")}
          {field("الجديدة مرة أخرى", "again", "new-password")}
          <label className={s.agree}><input type="checkbox" checked={shown} onChange={() => setShown(!shown)} />أظهر ما أكتبه</label>
          <p className={s.hint}>8 أحرف على الأقل. سيُغلق حسابك على أي جهاز آخر.</p>
          <button className={`button yellow ${s.go}`} disabled={pending}>{pending ? "لحظة واحدة" : "احفظ كلمة المرور"}</button>
        </form>
        {first && <form action={logout}><button className={s.leave}>تسجيل الخروج</button></form>}
      </main>
    </div>
  );
}
