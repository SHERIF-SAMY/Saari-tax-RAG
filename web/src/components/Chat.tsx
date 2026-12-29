"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { deleteChat, logout } from "@/lib/actions";
import { takeDraft } from "@/lib/draft";
import type { Me, Session } from "@/lib/types";
import { suggestionsOf, useChat, type Turn } from "@/lib/useChat";
import { Conversation } from "./Conversation";
import { Face, Logo } from "./Saari";
import s from "./Chat.module.css";

const SAMPLES = ["عندي محل، مبيعاته 600 ألف في السنة، هدفع كام؟", "بعت شقة ورثتها، عليا ضريبة؟", "How long is a temporary tax card valid?"];

// Kept outside the component: a new chat gets its own address after the first answer, and the component starts again.
let dialect = false;

export function Chat({ id, name, role, sessions, first }: { id: string | null; name: string; role: Me["role"]; sessions: Session[]; first: Turn[] }) {
  const router = useRouter();
  const chat = useChat(first, id);
  const [text, setText] = useState("");
  const [egyptian, setEgyptian] = useState(dialect);
  const [menu, setMenu] = useState(false);
  const started = useRef(false);
  const { turns, waiting } = chat;
  const last = turns.at(-1);

  const ask = async (question: string) => {
    if (waiting || !question.trim()) return;
    setText("");
    const session = await chat.ask(question, egyptian);
    if (session && !id) router.replace(`/chat/${session}`, { scroll: false }); // the new chat gets its address and its place in the list
  };

  // A question written on the landing page, before signing in.
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const draft = id ? "" : takeDraft();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- it can only be read in the browser
    if (draft) void ask(draft);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // Read each exchange from its question, once it is asked and again when its answer has come.
  useEffect(() => {
    if (last) document.getElementById(last.key)?.scrollIntoView({ block: "start" });
  }, [last?.key, waiting]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className={s.page}>
      <header className={s.top}>
        <Logo size={44} />
        <button type="button" className="plain" onClick={() => setMenu(!menu)} aria-expanded={menu} aria-controls="side">{menu ? "أغلق" : "المحادثات"}</button>
      </header>
      <aside id="side" className={s.side} data-open={menu || undefined}>
        <div className={s.logo}><Logo size={50} /></div>
        <Link href="/chat" className="button" onClick={() => setMenu(false)}>محادثة جديدة</Link>
        <nav aria-label="محادثاتك">
          {sessions.map((c) => <Link key={c.id} href={`/chat/${c.id}`} aria-current={c.id === id ? "page" : undefined} dir="auto" onClick={() => setMenu(false)}>{c.title || "محادثة بدون سؤال"}</Link>)}
        </nav>
        <div className={s.account}>
          {role === "support" && <Link href="/desk">أسئلة المستخدمين</Link>}
          {role === "admin" && <Link href="/admin/team">الإدارة</Link>}
          <Link href="/profile">ملفي الضريبي</Link>
          <a href="https://sherif-samy.github.io/Saari-tax-RAG/">خريطة القوانين</a>
          <form action={logout}><button><bdi>{name}</bdi>، تسجيل الخروج</button></form>
          <p>مشروع مستقل، لا يتبع مصلحة الضرائب المصرية</p>
        </div>
      </aside>
      <main className={s.main}>
        <div className={s.column}>
          {id && <Remove id={id} />}
          {turns.length ? (
            <Conversation turns={turns} onRetry={ask} />
          ) : (
            <div className={s.empty}>
              <Face size={96} />
              <h1>احكِ لي حالتك</h1>
              <p>اكتبها كما تحكيها لصديق. لا تكتب رقمك القومي أو كلمة مرورك.</p>
              <div>{SAMPLES.map((q) => <button key={q} type="button" className="plain" dir="auto" onClick={() => ask(q)}>{q}</button>)}</div>
            </div>
          )}
          <div className={s.composer}>
            {!waiting && last?.reply && suggestionsOf(last.reply.id).length > 0 && (
              <div className={s.next}>{suggestionsOf(last.reply.id).map((q) => <button key={q} type="button" className="plain" dir="auto" onClick={() => ask(q)}>{q}</button>)}</div>
            )}
            <form onSubmit={(e) => { e.preventDefault(); void ask(text); }}>
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(text); } }}
                rows={1}
                maxLength={2000}
                aria-label="سؤالك"
                placeholder="اكتب سؤالك، بدون رقمك القومي"
                dir="auto"
              />
              <button className="button" disabled={waiting}>اسأل</button>
            </form>
            <div className={s.below}>
              <span>إجابات استرشادية، وليست رأيا رسميا أو ملزما.</span>
              <label><input type="checkbox" checked={egyptian} onChange={(e) => setEgyptian((dialect = e.target.checked))} />الرد بالعامية</label>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

function Remove({ id }: { id: string }) {
  const [sure, setSure] = useState(false);
  const [failed, setFailed] = useState(false);
  const [busy, start] = useTransition();
  if (!sure) return <button type="button" className={`plain ${s.remove}`} onClick={() => setSure(true)}>احذف المحادثة</button>;
  return (
    <div className={s.sure} role="group" aria-label="حذف المحادثة">
      <p>{failed ? "لم تُحذف المحادثة. حاول مرة أخرى." : "ستُحذف المحادثة نهائيا، ومعها أي رد من خدمة العملاء."}</p>
      <button type="button" className="button" disabled={busy} onClick={() => start(async () => { if ((await deleteChat(id)) === false) setFailed(true); })}>احذفها</button>
      <button type="button" className="plain" disabled={busy} onClick={() => setSure(false)}>إلغاء</button>
    </div>
  );
}
