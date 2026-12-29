"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useTransition } from "react";
import { answerTicket, logout, openTicket, passTicket, searchLaws, setAvailable } from "@/lib/actions";
import { day } from "@/lib/answer";
import { plain, questions, waited, withReference } from "@/lib/desk";
import type { Answered, DeskView, Law, Ticket } from "@/lib/types";
import { Logo } from "./Saari";
import shell from "./Chat.module.css";
import s from "./Desk.module.css";

const EVERY = 15_000; // the API takes three minutes of silence as an empty chair

export function Desk({ name, first, answered }: { name: string; first: DeskView; answered: Answered[] }) {
  const router = useRouter();
  const [desk, setDesk] = useState(first);
  const [tab, setTab] = useState<"open" | "answered">("open");
  const [chosen, setChosen] = useState<number | null>(null);
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  const [note, setNote] = useState("");
  const [offline, setOffline] = useState(false);
  const [menu, setMenu] = useState(false);
  const [changing, change] = useTransition();
  const asked = useRef(0);
  const ticket = desk.tickets.find((t) => t.id === chosen);

  const refresh = useCallback(async () => {
    const turn = ++asked.current;
    const response = await fetch("/api/desk", { cache: "no-store" }).catch(() => null);
    if (turn !== asked.current) return; // a later request knows more
    if (response?.status === 401) return router.push("/login");
    if (response?.status === 403) return router.push("/chat");
    setOffline(!response?.ok);
    if (response?.ok) setDesk(await response.json());
  }, [router]);

  useEffect(() => {
    const timer = setInterval(refresh, EVERY);
    return () => clearInterval(timer);
  }, [refresh]);
  useEffect(() => {
    document.title = `${desk.tickets.length ? `(${desk.tickets.length}) ` : ""}أسئلتي | ساري`;
  }, [desk.tickets.length]);

  const choose = async (id: number) => {
    setChosen(id);
    setNote("");
    if (!(await openTicket(id))) setNote("انتقل هذا السؤال إلى زميل، أو حذفه صاحبه.");
    void refresh();
  };
  const status = (available: boolean) =>
    change(async () => {
      const view = await setAvailable(available);
      asked.current++; // an answer that is still on its way has the old status
      if (view) setDesk(view);
      setOffline(!view);
    });
  const done = (text: string) => {
    setNote(text);
    setChosen(null);
    void refresh();
    router.refresh(); // the list of answered questions
  };

  return (
    <div className={shell.page}>
      <header className={shell.top}>
        <Logo size={44} />
        <button type="button" className="plain" onClick={() => setMenu(!menu)} aria-expanded={menu} aria-controls="side">{menu ? "أغلق" : "القائمة"}</button>
      </header>
      <aside id="side" className={`${shell.side} ${s.side}`} data-open={menu || undefined}>
        <div className={shell.logo}><Logo size={50} /></div>
        <nav aria-label="خدمة العملاء">
          <button type="button" aria-current={tab === "open" ? "page" : undefined} onClick={() => { setTab("open"); setMenu(false); }}>أسئلتي{desk.tickets.length > 0 && <b>{desk.tickets.length}</b>}</button>
          <button type="button" aria-current={tab === "answered" ? "page" : undefined} onClick={() => { setTab("answered"); setMenu(false); }}>تم الرد عليها</button>
        </nav>
        <fieldset className={s.status} disabled={changing}>
          <legend>حالتك</legend>
          <label><input type="radio" name="status" checked={desk.available} onChange={() => status(true)} />متاح، تصلني أسئلة</label>
          <label><input type="radio" name="status" checked={!desk.available} onChange={() => status(false)} />في استراحة</label>
        </fieldset>
        <div className={shell.account}>
          <Link href="/chat">اسأل ساري</Link>
          <Link href="/password">غيّر كلمة المرور</Link>
          <a href="https://sherif-samy.github.io/Saari-tax-RAG/">خريطة القوانين</a>
          <form action={logout}><button><bdi>{name}</bdi>، تسجيل الخروج</button></form>
        </div>
      </aside>
      {tab === "answered" ? (
        <main className={s.answered}>
          <h1>تم الرد عليها</h1>
          {answered.length === 0 && <p className={s.quiet}>لم ترد على أي سؤال بعد.</p>}
          {answered.map((a) => <article key={a.id}><h2 dir="auto">{a.question}</h2><p className={s.quiet}>طلب {a.id}، رددت عليه في {day(a.answered_at.slice(0, 10))}</p><p dir="auto" className={s.text}>{a.answer}</p></article>)}
        </main>
      ) : (
        <div className={s.desk} data-reading={ticket ? true : undefined}>
          <section className={s.list} aria-label="أسئلتك">
            <h1>أسئلتك</h1>
            <p className={s.quiet} role="status">
              {offline ? "انقطع الاتصال بالخدمة. نحاول من جديد." : desk.tickets.length ? questions(desk.tickets.length) : desk.available ? "لا توجد أسئلة الآن. السؤال الجديد يصلك هنا وحده." : "أنت في استراحة. اختر «متاح» لتصلك الأسئلة."}
              {desk.waiting > 0 && <><br />في الطابور {questions(desk.waiting)} بلا موظف</>}
            </p>
            {!desk.available && <button type="button" className={`button ${s.start}`} disabled={changing} onClick={() => status(true)}>ابدأ استقبال الأسئلة</button>}
            <ul>
              {desk.tickets.map((t) => (
                <li key={t.id}>
                  <button type="button" aria-current={t.id === chosen || undefined} onClick={() => choose(t.id)}>
                    <b dir="auto">{t.question}</b>
                    <span>{waited(t.waited)}{!t.opened && <em>جديد</em>}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <main className={s.main}>
            {note && <p role="status" className={s.note}>{note}</p>}
            {ticket ? (
              <Reading key={ticket.id} ticket={ticket} draft={drafts[ticket.id] ?? ""} onDraft={(text) => setDrafts({ ...drafts, [ticket.id]: text })} onBack={() => setChosen(null)} onDone={done} />
            ) : (
              !note && <p className={s.pick}>{desk.tickets.length ? "اختر سؤالا من القائمة لتقرأه وترد عليه." : "عندما يصلك سؤال، ستجد هنا ملخص المحادثة ومكان الرد."}</p>
            )}
          </main>
          <Laws onAdd={ticket ? (cite) => setDrafts({ ...drafts, [ticket.id]: withReference(drafts[ticket.id] ?? "", cite) }) : undefined} />
        </div>
      )}
    </div>
  );
}

const FAILED: Record<number, string> = {
  404: "لم يعد السؤال عندك: انتقل إلى زميل، أو حذفه صاحبه.",
  409: "لا يوجد زميل متاح الآن. بقي السؤال عندك.",
  401: "انتهت جلستك. انسخ ردك، ثم سجّل الدخول من جديد.",
};

function Reading({ ticket: t, draft, onDraft, onBack, onDone }: { ticket: Ticket; draft: string; onDraft: (text: string) => void; onBack: () => void; onDone: (text: string) => void }) {
  const [error, setError] = useState("");
  const [busy, start] = useTransition();
  const run = (work: () => Promise<number>, success: string) =>
    start(async () => {
      const status = await work();
      if (status === 204) onDone(success);
      else setError(FAILED[status] ?? "لم يتم ذلك. حاول مرة أخرى.");
    });
  return (
    <>
      <button type="button" className={`plain ${s.back}`} onClick={onBack}>كل الأسئلة</button>
      <div><h2 dir="auto">{t.question}</h2><p className={s.quiet}>طلب {t.id}، {waited(t.waited)}</p></div>
      {t.summary && <section><h3>ملخص المحادثة</h3><p dir="auto" className={s.text}>{t.summary}</p></section>}
      <section>
        <h3>{t.action === "unavailable" ? "لماذا وصلك السؤال" : "ما قاله ساري"}</h3>
        <p dir="auto" className={s.text}>{t.action === "unavailable" ? "لم يكن ساري متاحا وقت السؤال، فلم يجب عنه." : plain(t.reply)}</p>
      </section>
      <form onSubmit={(e) => { e.preventDefault(); if (draft.trim()) run(() => answerTicket(t.id, draft), "وصل ردك إلى المستخدم."); }}>
        <label>ردك<textarea value={draft} onChange={(e) => onDraft(e.target.value)} rows={8} maxLength={4000} required dir="auto" placeholder="اكتب الرد، واذكر المادة أو القرار الذي اعتمدت عليه" /></label>
        {error && <p role="alert" className={s.error}>{error}</p>}
        <div>
          <button className="button" disabled={busy}>أرسل الرد</button>
          <button type="button" className="plain" disabled={busy} onClick={() => run(() => passTicket(t.id), "انتقل السؤال إلى زميلك.")}>حوّله إلى زميل</button>
        </div>
      </form>
    </>
  );
}

function Laws({ onAdd }: { onAdd?: (cite: string) => void }) {
  const [found, setFound] = useState<Law[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [searching, start] = useTransition();
  const search = (query: string) =>
    start(async () => {
      const laws = await searchLaws(query);
      setFailed(!laws);
      setFound(laws);
    });
  return (
    <aside className={s.laws} aria-label="البحث في القوانين">
      <h2>ابحث في القوانين</h2>
      <form onSubmit={(e) => { e.preventDefault(); search(String(new FormData(e.currentTarget).get("q") ?? "")); }}>
        <input type="search" name="q" aria-label="كلمة أو رقم مادة" placeholder="كلمة أو رقم مادة" minLength={2} maxLength={200} required />
        <button className="plain" disabled={searching}>ابحث</button>
      </form>
      <p role="status" className={s.quiet}>{searching ? "يبحث الآن" : failed ? "لم يكتمل البحث. حاول مرة أخرى." : found?.length === 0 ? "لا نتائج. جرّب كلمة من نص القانون." : ""}</p>
      {found?.map((law) => (
        <article key={law.cite}>
          <h3>{law.cite}</h3>
          <p className={s.quiet}>{law.effective && `ساري من ${day(law.effective)}، `}صفحة {law.pages[0]}</p>
          <details><summary>{law.text.replace(/[*#|]+/g, " ").slice(0, 130).trim()}… <span>النص كاملا</span></summary><p className={s.law}>{law.text.replace(/[*#]+\s*/g, "")}</p></details>
          {onAdd && <button type="button" className="plain" onClick={() => onAdd(law.cite)}>أضف المرجع إلى الرد</button>}
        </article>
      ))}
    </aside>
  );
}
