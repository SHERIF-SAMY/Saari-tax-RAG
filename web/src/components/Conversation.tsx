"use client";

import Link from "next/link";
import { Fragment, useId, useState, useTransition } from "react";
import { handOff } from "@/lib/actions";
import { day, layout, withCites } from "@/lib/answer";
import { keepDraft } from "@/lib/draft";
import type { Citation, Reply } from "@/lib/types";
import type { Turn } from "@/lib/useChat";
import { Face } from "./Saari";
import s from "./Conversation.module.css";

const PROBLEMS = {
  login: "سجّل الدخول ليجيبك ساري. سؤالك محفوظ، وسيُرسل بعد الدخول.",
  limit: "أرسلت أسئلة كثيرة. انتظر دقيقة ثم أعد السؤال.",
  gone: "هذه المحادثة لم تعد موجودة. ابدأ محادثة جديدة.",
  down: "الخدمة غير متاحة الآن، ولم تتم الإجابة عن سؤالك. حاول بعد قليل.",
};

export function Conversation({ turns, small = false, onRetry }: { turns: Turn[]; small?: boolean; onRetry: (question: string) => void }) {
  return (
    <div className={s.list} data-small={small || undefined}>
      {turns.map((turn) => (
        <Fragment key={turn.key}>
          <p className={s.question} dir="auto" id={turn.key}>{turn.question}</p>
          {turn.reply ? (
            <Answered reply={turn.reply} small={small} />
          ) : turn.problem ? (
            <div role="alert" className={s.problem}>
              <p>{PROBLEMS[turn.problem]}</p>
              {turn.problem === "login" && <Link href="/login" className="button" onClick={() => keepDraft(turn.question)}>سجّل الدخول</Link>}
              {(turn.problem === "limit" || turn.problem === "down") && <button type="button" className="plain" onClick={() => onRetry(turn.question)}>أعد السؤال</button>}
            </div>
          ) : (
            <p role="status" className={s.waiting}><Face size={small ? 34 : 40} mood="searching" />يبحث ساري في القوانين. قد يستغرق ذلك نصف دقيقة.</p>
          )}
        </Fragment>
      ))}
    </div>
  );
}

function Answered({ reply, small }: { reply: Reply; small: boolean }) {
  const [open, setOpen] = useState<number | null>(null);
  const base = useId();
  const { lead, blocks } = layout(reply.answer);
  // The numbers of an answer are places in the list the model read, such as 5 and 8. A reader expects 1 and 2.
  const place = new Map(reply.citations.map((c, i) => [c.n, i + 1]));

  const show = (n: number) => {
    setOpen(n);
    requestAnimationFrame(() => document.getElementById(`${base}${n}`)?.scrollIntoView({ block: "nearest" }));
  };
  const rich = (text: string) =>
    withCites(text).map((part, i) =>
      typeof part === "string" ? part : place.has(part) ? (
        <button key={i} type="button" className={s.cite} onClick={() => show(part)} aria-label={`افتح المصدر ${place.get(part)}`}>{place.get(part)}</button>
      ) : null,
    );

  return (
    <article className={s.answer}>
      {!small && <Face size={40} />}
      <div className={s.body}>
        <p className={s.lead} data-long={lead.length > 180 || undefined} dir="auto">{rich(lead)}</p>
        {blocks.map((block, i) =>
          block.kind === "text" ? (
            <p key={i} dir="auto">{rich(block.text)}</p>
          ) : (
            <ol key={i} className={s.steps} dir="auto">{block.items.map((item, j) => <li key={j}><b>{j + 1}</b><span>{rich(item)}</span></li>)}</ol>
          ),
        )}
        {reply.citations.length > 0 && (
          <section aria-label="المصادر">
            <h3 className={s.label}>المصادر</h3>
            <ol className={s.sources}>
              {reply.citations.map((c) => (
                <Source key={c.n} id={`${base}${c.n}`} place={place.get(c.n)!} citation={c} open={open === c.n} onToggle={() => setOpen(open === c.n ? null : c.n)} />
              ))}
            </ol>
          </section>
        )}
        {!small && reply.action !== "small_talk" && <Support reply={reply} />}
      </div>
    </article>
  );
}

function Source({ id, place, citation: c, open, onToggle }: { id: string; place: number; citation: Citation; open: boolean; onToggle: () => void }) {
  const about = [
    c.effective ? `ساري من ${day(c.effective)}` : c.issued ? `صدر في ${day(c.issued)}` : "",
    c.pages.length ? `صفحة ${c.pages.length > 1 ? `${c.pages[0]} إلى ${c.pages.at(-1)}` : c.pages[0]}` : "",
  ].filter(Boolean).join("، ");
  return (
    <li id={id}>
      <button type="button" onClick={onToggle} aria-expanded={open}>
        <b>{place}</b>
        <span><strong>{c.cite}</strong>{about && <><br />{about}</>}</span>
        <em>{open ? "أغلق" : "اقرأ النص"}</em>
      </button>
      {open && (
        <div className={s.text}>
          <blockquote>{c.quotes.map((q, i) => <p key={i}>{q.replace(/\*+\s*/g, "")}</p>)}</blockquote>
          {c.deadlines.map((d) => (
            <p key={d.action}>{d.action}: {d.state === "closed" ? "انتهى الميعاد في" : d.state === "open" ? "متاح حتى" : `يبدأ في ${day(d.opens)} وينتهي في`} {day(d.closes)}</p>
          ))}
        </div>
      )}
    </li>
  );
}

function Support({ reply }: { reply: Reply }) {
  const [ticket, setTicket] = useState(reply.ticket);
  const [asking, setAsking] = useState(false);
  const [failed, setFailed] = useState(false);
  const [sending, start] = useTransition();
  if (reply.supportAnswer)
    return <section className={s.staff}><h3 className={s.label}>رد خدمة العملاء</h3><p dir="auto">{reply.supportAnswer}</p></section>;
  if (ticket) return <p role="status" className={s.sent}>وصل سؤالك إلى خدمة العملاء، ورقم الطلب {ticket}. سيظهر الرد هنا.</p>;
  if (!asking) return <button type="button" className={`plain ${s.hand}`} onClick={() => setAsking(true)}>حوّل سؤالي إلى موظف</button>;
  return (
    <section className={s.consent}>
      <h3>هل توافق على التحويل؟</h3>
      <p>سيقرأ الموظف سؤالك وملخص هذه المحادثة، وسيظهر رده هنا.</p>
      {failed && <p role="alert" className={s.failed}>لم يصل الطلب. حاول مرة أخرى.</p>}
      <div>
        <button
          type="button"
          className="button"
          disabled={sending}
          onClick={() => start(async () => { const n = await handOff(reply.id); setTicket(n); setFailed(n === null); })}
        >
          {sending ? "يُرسل الآن" : "حوّل سؤالي"}
        </button>
        <button type="button" className="plain" disabled={sending} onClick={() => setAsking(false)}>إلغاء</button>
      </div>
    </section>
  );
}
