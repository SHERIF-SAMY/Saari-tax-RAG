import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { ProfileForm } from "@/components/ProfileForm";
import { Logo } from "@/components/Saari";
import { api, ApiError } from "@/lib/api";
import { day } from "@/lib/answer";
import { warning } from "@/lib/profile";
import type { Profile } from "@/lib/types";
import s from "@/components/ProfileForm.module.css";

export const metadata: Metadata = { title: "ملفي الضريبي" };

export default async function Page() {
  const profile = await api<Profile>("/profile").catch((error) => {
    if (error instanceof ApiError && error.status === 401) redirect("/login");
    if (error instanceof ApiError && error.status === 403) redirect("/password"); // the password from the admin is not changed yet
    throw error;
  });
  const warnings = [
    [warning("البطاقة الضريبية", profile.card_until), profile.card_until],
    [warning("السجل التجاري", profile.register_until), profile.register_until],
  ].filter(([text]) => text);
  return (
    <div className={s.page}>
      <header className={s.top}><Logo size={46} /><Link href="/chat" className="plain">المحادثات</Link></header>
      <main className={s.main}>
        <h1>ملفي الضريبي</h1>
        <p className={s.intro}>يستخدمه ساري ليجيبك حسب حالتك دون أن يسألك كل مرة. كل البيانات اختيارية.</p>
        {warnings.map(([text, date]) => <p key={text} className={s.warning}><b>{text}</b> التاريخ المسجل: {day(date!)}</p>)}
        <ProfileForm profile={profile} />
      </main>
    </div>
  );
}
