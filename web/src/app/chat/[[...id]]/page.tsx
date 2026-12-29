import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { Chat } from "@/components/Chat";
import { api, ApiError } from "@/lib/api";
import type { Me, Message, Session } from "@/lib/types";
import type { Turn } from "@/lib/useChat";

export const metadata: Metadata = { title: "المحادثة" };

export default async function Page({ params }: { params: Promise<{ id?: string[] }> }) {
  const id = (await params).id?.[0] ?? null;
  const load = () =>
    Promise.all([
      api<Me>("/me"),
      api<Session[]>("/sessions"),
      id ? api<Message[]>(`/sessions/${encodeURIComponent(id)}`) : [],
    ]);
  const [me, sessions, messages] = await load().catch((error) => {
    if (error instanceof ApiError && error.status === 401) redirect("/login");
    if (error instanceof ApiError && error.status === 403) redirect("/password"); // the password from the admin is not changed yet
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  });
  const turns: Turn[] = messages.map((m) => ({
    key: `m${m.id}`,
    question: m.question,
    reply: { id: m.id, action: m.action, answer: m.answer, citations: m.citations, ticket: m.handoff, supportAnswer: m.support_answer, good: m.good },
  }));
  return <Chat key={id ?? "new"} id={id} name={me.name} role={me.role} sessions={sessions} first={turns} />;
}
