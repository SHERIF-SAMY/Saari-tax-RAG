import { api, ApiError } from "@/lib/api";
import type { Answer } from "@/lib/types";

/** One question. The first question of a chat also opens the chat. A route and not a server action: actions wait for each other, and an answer takes seconds. */
export async function POST(request: Request) {
  const { session, question, egyptian } = await request.json().catch(() => ({}));
  if (typeof question !== "string" || !question.trim() || question.length > 2000) return Response.json({}, { status: 422 });
  let id = "";
  try {
    id = typeof session === "string" && session ? session : (await api<{ id: string }>("/sessions", { method: "POST" })).id;
    const answer = await api<Answer>(`/sessions/${encodeURIComponent(id)}/messages`, {
      method: "POST",
      body: { question, egyptian: egyptian === true },
      seconds: 180,
    });
    return Response.json({ session: id, answer });
  } catch (error) {
    if (id && !session) await api(`/sessions/${id}`, { method: "DELETE" }).catch(() => {}); // leave no empty chat behind
    return Response.json({}, { status: error instanceof ApiError ? error.status : 500 });
  }
}
