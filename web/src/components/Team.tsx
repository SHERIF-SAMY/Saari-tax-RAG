"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import { addEmployee, logout, newPassword, setActive } from "@/lib/actions";
import { questions, span } from "@/lib/desk";
import type { Employee, FirstLogin, Step, TeamView } from "@/lib/types";
import { Logo } from "./Saari";
import shell from "./Chat.module.css";
import s from "./Team.module.css";

const STATES: Record<Employee["state"], string> = { available: "متاح", break: "في استراحة", away: "الشاشة مغلقة", new: "لم يغيّر كلمة المرور المؤقتة", stopped: "الحساب متوقف" };
const STEPS: Record<Step["action"], string> = { add: "أضاف", password: "أعطى كلمة مرور جديدة إلى", stop: "أوقف", start: "أعاد" };
const when = new Intl.DateTimeFormat("ar-EG-u-nu-latn", { dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Cairo" });

export function Team({ name, team }: { name: string; team: TeamView }) {
  const router = useRouter();
  const [menu, setMenu] = useState(false);
  const [adding, setAdding] = useState(false);
  const [asking, setAsking] = useState<{ id: string; what: "stop" | "password" } | null>(null);
  const [login, setLogin] = useState<FirstLogin | null>(null);
  const [error, setError] = useState("");
  const [busy, start] = useTransition();
  const working = team.employees.filter((e) => e.state !== "stopped");
  const free = working.filter((e) => e.state === "available").length;
  const open = working.reduce((sum, e) => sum + e.open, 0);

  useEffect(() => {
    const timer = setInterval(() => router.refresh(), 20_000);
    return () => clearInterval(timer);
  }, [router]);

  const show = (result: FirstLogin | string) => {
    if (typeof result === "string") return setError(result);
    setError("");
    setAdding(false);
    setAsking(null);
    setLogin(result);
  };
  const active = (id: string, value: boolean) =>
    start(async () => {
      const problem = await setActive(id, value);
      setError(problem);
      if (!problem) setAsking(null);
    });

  return (
    <div className={shell.page}>
      <header className={shell.top}>
        <Logo size={44} />
        <button type="button" className="plain" onClick={() => setMenu(!menu)} aria-expanded={menu} aria-controls="side">{menu ? "أغلق" : "القائمة"}</button>
      </header>
      <aside id="side" className={shell.side} data-open={menu || undefined}>
        <div className={shell.logo}><Logo size={50} /></div>
        <nav aria-label="الإدارة"><Link href="/admin/team" aria-current="page">خدمة العملاء</Link></nav>
        <div className={shell.account}>
          <Link href="/chat">اسأل ساري</Link>
          <Link href="/password">غيّر كلمة المرور</Link>
          <form action={logout}><button><bdi>{name}</bdi>، تسجيل الخروج</button></form>
        </div>
      </aside>
      <main className={s.main}>
        <div className={s.head}>
          <div>
            <h1>خدمة العملاء</h1>
            <p>{open ? `${questions(open)} قيد الرد` : "لا توجد أسئلة قيد الرد"}، وعدد المتاحين الآن {free}.</p>
          </div>
          {!adding && <button type="button" className="button" onClick={() => { setAdding(true); setLogin(null); setError(""); }}>أضف موظفا</button>}
        </div>
        {team.waiting > 0 && <p className={s.warn}><b>في الطابور {questions(team.waiting)} بلا موظف.</b> {free ? "كل المتاحين وصلوا إلى الحد الأقصى." : "لا يوجد موظف متاح الآن."}</p>}
        {adding && (
          <form className={s.box} onSubmit={(e) => { e.preventDefault(); const typed = String(new FormData(e.currentTarget).get("name") ?? ""); start(async () => show(await addEmployee(typed))); }}>
            <label>اسم المستخدم للموظف<input name="name" required minLength={3} maxLength={40} autoComplete="off" autoCapitalize="none" spellCheck={false} dir="auto" autoFocus /></label>
            <p>من 3 إلى 40 حرفا بدون مسافات. سيعطيك ساري كلمة مرور مؤقتة لتسلمها إليه.</p>
            <div><button className="button" disabled={busy}>أنشئ الحساب</button><button type="button" className="plain" disabled={busy} onClick={() => { setAdding(false); setError(""); }}>إلغاء</button></div>
          </form>
        )}
        {error && <p role="alert" className={s.error}>{error}</p>}
        {login && <NewLogin key={login.password} login={login} onClose={() => setLogin(null)} />}
        <section>
          <h2>الموظفون</h2>
          {team.employees.length === 0 ? <p className={s.quiet}>لا يوجد موظفون بعد. أضف أول موظف لتصله الأسئلة التي لا يجيب عنها ساري.</p> : (
            <ul className={s.people}>
              {team.employees.map((e) => (
                <li key={e.id} data-stopped={e.state === "stopped" || undefined}>
                  <div className={s.who}><b><bdi>{e.name}</bdi></b><span data-state={e.state}>{STATES[e.state]}</span></div>
                  <dl>
                    <div><dt>أسئلة مفتوحة</dt><dd>{e.open} من {team.limit}</dd></div>
                    <div><dt>أطول انتظار</dt><dd>{e.waited === null ? "لا يوجد" : span(e.waited)}</dd></div>
                    <div><dt>رد عليها في آخر 24 ساعة</dt><dd>{e.answered}</dd></div>
                  </dl>
                  {asking?.id === e.id ? (
                    <div className={s.sure} role="group" aria-label="تأكيد">
                      <p>{asking.what === "stop" ? "سيخرج من حسابه فورا، وتنتقل أسئلته المفتوحة إلى زملائه. تبقى ردوده محفوظة." : "ستتوقف كلمة مروره الحالية، ويخرج من حسابه فورا."}</p>
                      {asking.what === "stop"
                        ? <button type="button" className="button" disabled={busy} onClick={() => active(e.id, false)}>أوقف الحساب</button>
                        : <button type="button" className="button" disabled={busy} onClick={() => start(async () => show(await newPassword(e.id)))}>أنشئ كلمة جديدة</button>}
                      <button type="button" className="plain" disabled={busy} onClick={() => setAsking(null)}>إلغاء</button>
                    </div>
                  ) : (
                    <div className={s.acts}>
                      {e.state === "stopped" ? <button type="button" className="plain" disabled={busy} onClick={() => active(e.id, true)}>أعد الحساب</button> : (
                        <>
                          <button type="button" className="plain" onClick={() => { setAsking({ id: e.id, what: "password" }); setLogin(null); setError(""); }}>كلمة مرور جديدة</button>
                          <button type="button" className="plain" onClick={() => { setAsking({ id: e.id, what: "stop" }); setLogin(null); setError(""); }}>أوقف الحساب</button>
                        </>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
        <div className={s.two}>
          <section>
            <h2>كيف يُوزَّع السؤال الجديد</h2>
            <p>يصل إلى الموظف المتاح الذي عنده أقل أسئلة مفتوحة. ولو تساوى اثنان، يصل إلى من انتظر أطول. الحد الأقصى {team.limit} لكل موظف.</p>
            <p>{team.next ? <>السؤال التالي سيذهب إلى <b><bdi>{team.next}</bdi></b>.</> : "السؤال التالي سينتظر في الطابور حتى يتاح موظف."}</p>
          </section>
          <section>
            <h2>آخر ما فعلته الإدارة</h2>
            {team.log.length === 0 && <p className={s.quiet}>لا شيء بعد.</p>}
            <ol className={s.log}>{team.log.map((l) => <li key={l.id}><span><bdi>{l.admin}</bdi> {STEPS[l.action]} <b><bdi>{l.target}</bdi></b></span><time dateTime={l.at}>{when.format(new Date(l.at))}</time></li>)}</ol>
          </section>
        </div>
      </main>
    </div>
  );
}

function NewLogin({ login, onClose }: { login: FirstLogin; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const copy = () => navigator.clipboard?.writeText(login.password).then(() => setCopied(true), () => setCopied(false));
  return (
    <section className={s.box} role="status">
      <h2>كلمة المرور المؤقتة للموظف <bdi>{login.name}</bdi></h2>
      <p><code dir="ltr">{login.password}</code></p>
      <p>تظهر هذه المرة فقط. سلّمها إليه بنفسك، وسيختار كلمة جديدة عند أول دخول.</p>
      <div><button type="button" className="button" onClick={copy}>{copied ? "نُسخت" : "انسخ الكلمة"}</button><button type="button" className="plain" onClick={onClose}>سلّمتها، أخفها</button></div>
    </section>
  );
}
