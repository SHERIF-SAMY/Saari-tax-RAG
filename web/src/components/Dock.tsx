"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useChat } from "@/lib/useChat";
import { Conversation } from "./Conversation";
import { Face } from "./Saari";
import s from "./Dock.module.css";

// What Saari says beside each part of the page (data-say in page.tsx).
const SAY: Record<string, { line: string; ask: string[] }> = {
  top: { line: "أهلا، أنا ساري. اسألني عن ضرايبك.", ask: ["عندي محل، مبيعاته 600 ألف في السنة، هدفع كام؟", "بعت شقة ورثتها، عليا ضريبة؟"] },
  how: { line: "كل إجابة معاها نص المادة. جرّب.", ask: ["إيه الدفاتر المطلوبة من المشروعات الصغيرة؟"] },
  questions: { line: "عندك سؤال تاني؟ اسألني.", ask: ["هفتح فرع تاني للمحل، أبلغ الضرايب إزاي؟"] },
  map: { line: "تحب تعرف مين عدّل القانون ده؟", ask: ["مين مدّ ميعاد قانون 5 لسنة 2025؟"] },
};

/** The part of the page in the middle of the screen. */
function usePart() {
  const [part, setPart] = useState("top");
  useEffect(() => {
    const seen = new IntersectionObserver(
      (entries) => entries.forEach((e) => { if (e.isIntersecting) setPart((e.target as HTMLElement).dataset.say ?? "top"); }),
      { rootMargin: "-50% 0px -50% 0px" },
    );
    document.querySelectorAll("[data-say]").forEach((el) => seen.observe(el));
    return () => seen.disconnect();
  }, []);
  return part;
}

/** Saari stands at the side of the landing page, suggests questions, and opens into a small chat. */
export function Dock() {
  const { line, ask: samples } = SAY[usePart()];
  const chat = useChat(); // it lives here, so closing the panel loses nothing
  const [open, setOpen] = useState(false);
  const face = useRef<HTMLButtonElement>(null);
  const start = (question?: string) => {
    setOpen(true);
    if (question) void chat.ask(question);
  };
  const close = () => {
    setOpen(false);
    requestAnimationFrame(() => face.current?.focus({ preventScroll: true }));
  };
  return (
    <div className={s.layer}>
      <div className={s.lane}>
        <aside className={s.dock} aria-label="ساري، المساعد">
          {open ? (
            <Panel chat={chat} samples={samples} onClose={close} />
          ) : (
            <>
              <div className={s.bubble}>
                <p>{line}</p>
                {samples.map((q) => <button key={q} type="button" onClick={() => start(q)}>{q}</button>)}
              </div>
              <button type="button" ref={face} className={s.open} onClick={() => start()} aria-label="افتح محادثة مع ساري"><Face size={112} /></button>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}

function Panel({ chat, samples, onClose }: { chat: ReturnType<typeof useChat>; samples: string[]; onClose: () => void }) {
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState("");
  const { turns, waiting, id } = chat;

  useEffect(() => {
    if (window.matchMedia("(pointer: fine)").matches) input.current?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when the panel opens
  }, []);
  // Show the last question at the top, so that its answer is read from the start.
  useEffect(() => {
    const box = log.current, last = turns.at(-1);
    const question = last && document.getElementById(last.key);
    if (box && question) box.scrollTop += question.getBoundingClientRect().top - box.getBoundingClientRect().top - 12;
  }, [turns]);

  return (
    <section className={s.panel} aria-label="محادثة سريعة مع ساري">
      <header><Face size={46} mood={waiting ? "searching" : "calm"} /><b>ساري</b><button type="button" onClick={onClose} aria-label="أغلق المحادثة">✕</button></header>
      <div className={s.sheet}>
        <div className={s.log} ref={log}>
          {turns.length ? (
            <Conversation turns={turns} small onRetry={(q) => void chat.ask(q)} />
          ) : (
            <div className={s.empty}><p>اسألني عن ضرايبك، وهقولك الإجابة ومكانها في القانون.</p>{samples.map((q) => <button key={q} type="button" onClick={() => void chat.ask(q)}>{q}</button>)}</div>
          )}
        </div>
        {id && !waiting && <Link href={`/chat/${id}`} className={s.full}>افتح المحادثة كاملة</Link>}
        <form onSubmit={(e) => { e.preventDefault(); if (!waiting && draft.trim()) { void chat.ask(draft); setDraft(""); } }}>
          <input ref={input} value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="سؤالك" placeholder="اكتب سؤالك" maxLength={2000} autoComplete="off" dir="auto" />
          <button className="button" disabled={waiting}>اسأل</button>
        </form>
        <small>إجابة استرشادية، وليست رأيا رسميا.</small>
      </div>
    </section>
  );
}
