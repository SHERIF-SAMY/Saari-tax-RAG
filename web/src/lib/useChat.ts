"use client";

import { useRef, useState } from "react";
import type { Answer, Reply } from "./types";

export type Turn = { key: string; question: string; reply?: Reply; problem?: "login" | "limit" | "gone" | "down" };

/** Suggestions come with a new answer and are not saved with the chat. Kept here, they survive the move to the address of the chat. */
const suggested = new Map<number, string[]>();
export const suggestionsOf = (message: number) => suggested.get(message) ?? [];

const PROBLEMS: Record<number, Turn["problem"]> = { 401: "login", 404: "gone", 429: "limit" };

/** The questions and answers of one chat. The first answer gives the chat its id. */
export function useChat(first: Turn[] = [], session: string | null = null) {
  const [turns, setTurns] = useState(first);
  const [id, setId] = useState(session);
  const busy = useRef(false);
  const [waiting, setWaiting] = useState(false);

  /** Returns the id of the chat when the answer has come. */
  async function ask(text: string, egyptian = false): Promise<string | null> {
    const question = text.trim();
    if (!question || busy.current) return null;
    busy.current = true;
    setWaiting(true);
    const key = crypto.randomUUID();
    const finish = (change: Partial<Turn>) => setTurns((all) => all.map((t) => (t.key === key ? { ...t, ...change } : t)));
    setTurns((all) => [...all.filter((t) => !t.problem), { key, question }]);
    try {
      const response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session: id, question, egyptian }),
      });
      if (!response.ok) {
        finish({ problem: PROBLEMS[response.status] ?? "down" });
        return null;
      }
      const { session: chat, answer }: { session: string; answer: Answer } = await response.json();
      suggested.set(answer.message, answer.suggestions);
      setId(chat);
      finish({ reply: { id: answer.message, action: answer.action, answer: answer.answer, citations: answer.citations, ticket: null, supportAnswer: null, good: null } });
      return chat;
    } catch {
      finish({ problem: "down" });
      return null;
    } finally {
      busy.current = false;
      setWaiting(false);
    }
  }

  return { turns, id, waiting, ask };
}
