"use client";

import Link from "next/link";
import { useActionState, useState } from "react";
import { login, register } from "@/lib/actions";
import { LawGraph } from "./LawGraph";
import { Logo, Robot } from "./Saari";
import s from "./AuthForm.module.css";

/** Sign in or register: one card over the law graph. Saari looks over its edge, and closes its eyes for the password. */
export function AuthForm({ isNew = false }: { isNew?: boolean }) {
  const [state, action, pending] = useActionState(isNew ? register : login, undefined);
  const [shown, setShown] = useState(false);
  const [typing, setTyping] = useState(false);
  return (
    <div className={s.page}>
      <LawGraph className={s.graph} />
      <header className={s.bar}><Logo light size={52} /><Link href="/">الرئيسية</Link></header>
      <main className={s.main}>
        <div className={s.peek}><Robot mood={typing && !shown ? "shy" : "calm"} box="0 0 200 160" /></div>
        <form action={action} className={s.card}>
          <h1>{isNew ? "أنشئ حسابك" : "أهلا بعودتك"}</h1>
          {state && <p role="alert" className={s.error}>{state.error}</p>}
          <label className={s.field}>
            اسم المستخدم
            <input name="name" autoComplete="username" autoCapitalize="none" spellCheck={false} required minLength={isNew ? 3 : undefined} maxLength={40} defaultValue={state?.name} dir="auto" />
          </label>
          <div className={s.password}>
            <label className={s.field}>
              كلمة المرور
              <input
                name="password"
                type={shown ? "text" : "password"}
                autoComplete={isNew ? "new-password" : "current-password"}
                required
                minLength={isNew ? 8 : undefined}
                onFocus={() => setTyping(true)}
                onBlur={() => setTyping(false)}
                dir="ltr"
              />
            </label>
            <button type="button" onClick={() => setShown(!shown)} aria-pressed={shown}>{shown ? "إخفاء" : "إظهار"}</button>
          </div>
          {isNew && (
            <>
              <p className={s.hint}>الاسم بدون مسافات، وكلمة المرور 8 أحرف على الأقل.</p>
              <label className={s.agree}><input type="checkbox" name="agree" required />أوافق على حفظ محادثاتي، ويمكنني حذفها في أي وقت.</label>
            </>
          )}
          <button className={`button yellow ${s.go}`} disabled={pending}>{pending ? "لحظة واحدة" : isNew ? "أنشئ الحساب" : "سجّل الدخول"}</button>
          <p className={s.other}>
            {isNew ? "لديك حساب؟ " : "ليس لديك حساب؟ "}
            <Link href={isNew ? "/login" : "/register"}>{isNew ? "سجّل الدخول" : "أنشئ حسابا"}</Link>
          </p>
        </form>
      </main>
    </div>
  );
}
