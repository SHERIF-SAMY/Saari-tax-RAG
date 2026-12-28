"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { api, ApiError, COOKIE } from "./api";

export type FormState = { error: string; name: string } | undefined;

async function enter(path: string, form: FormData, errors: Record<number, string>): Promise<FormState> {
  const name = String(form.get("name") ?? "").trim();
  try {
    const { token } = await api<{ token: string }>(path, { method: "POST", body: { name, password: String(form.get("password") ?? "") } });
    (await cookies()).set(COOKIE, token, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      maxAge: 7 * 24 * 3600, // as long as a login lasts in the API
    });
  } catch (error) {
    const status = error instanceof ApiError ? error.status : 500;
    return { name, error: errors[status] ?? "الخدمة غير متاحة الآن. حاول بعد قليل." };
  }
  redirect("/chat");
}

const WAIT = "محاولات كثيرة من جهازك. انتظر ربع ساعة ثم حاول.";

export async function login(_: FormState, form: FormData) {
  const wrong = "اسم المستخدم أو كلمة المرور غير صحيحة.";
  return enter("/auth/login", form, { 401: wrong, 422: wrong, 429: WAIT });
}

export async function register(_: FormState, form: FormData) {
  if (!form.get("agree")) return { name: String(form.get("name") ?? ""), error: "وافق على حفظ محادثاتك لتنشئ الحساب." };
  return enter("/auth/register", form, {
    409: "هذا الاسم مستخدم. اختر اسما آخر.",
    422: "الاسم من 3 إلى 40 حرفا بدون مسافات، وكلمة المرور 8 أحرف على الأقل.",
    429: "أُنشئت حسابات كثيرة من جهازك. حاول بعد ساعة.",
  });
}

export async function logout() {
  try {
    await api("/auth/logout", { method: "POST" });
  } catch {} // the cookie goes anyway
  (await cookies()).delete(COOKIE);
  redirect("/");
}

/** Called only after the user agrees: an employee will read the question and a summary of the chat. */
export async function handOff(message: number): Promise<number | null> {
  try {
    return (await api<{ ticket: number }>(`/messages/${Number(message)}/handoff`, { method: "POST", seconds: 90 })).ticket;
  } catch {
    return null;
  }
}

export async function deleteChat(id: string) {
  try {
    await api(`/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)) return false;
  }
  redirect("/chat");
}
