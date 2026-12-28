"use client";

import { useRouter } from "next/navigation";
import { keepDraft } from "@/lib/draft";

/** Ask from the landing page: the question goes to the chat, by way of the sign in when needed. */
export function AskBox({ className }: { className?: string }) {
  const router = useRouter();
  return (
    <form
      className={className}
      onSubmit={(e) => {
        e.preventDefault();
        const question = String(new FormData(e.currentTarget).get("question")).trim();
        if (question) keepDraft(question);
        router.push("/chat");
      }}
    >
      <input name="question" aria-label="سؤالك" placeholder="عندي محل بقالة، هدفع ضريبة كام؟" maxLength={2000} autoComplete="off" dir="auto" />
      <button className="button yellow">اسأل ساري</button>
    </form>
  );
}

export function Sample({ question, topic }: { question: string; topic: string }) {
  const router = useRouter();
  return (
    <button type="button" onClick={() => { keepDraft(question); router.push("/chat"); }}>
      <b dir="auto">{question}</b>
      <span dir="auto">{topic}</span>
    </button>
  );
}
