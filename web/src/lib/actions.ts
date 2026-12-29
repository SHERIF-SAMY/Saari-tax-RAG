"use server";

import { cookies } from "next/headers";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { api, ApiError, COOKIE } from "./api";
import { read } from "./profile";
import type { DeskView, FirstLogin, Law, Me } from "./types";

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
  const me = await api<Me>("/me").catch(() => null);
  redirect(home(me));
}

function home(me: Me | null) {
  if (me?.temporary) return "/password";
  return me?.role === "admin" ? "/admin/team" : me?.role === "support" ? "/desk" : "/chat";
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

export async function changePassword(_: string | undefined, form: FormData): Promise<string | undefined> {
  const [password, next, again] = ["password", "new", "again"].map((key) => String(form.get(key) ?? ""));
  if (next !== again) return "الكلمتان الجديدتان غير متطابقتين.";
  try {
    await api("/me/password", { method: "POST", body: { password, new: next } });
  } catch (error) {
    const status = error instanceof ApiError ? error.status : 500;
    if (status === 401) redirect("/login");
    return { 403: "كلمة المرور الحالية غير صحيحة.", 409: "اختر كلمة مختلفة عن الحالية.", 422: "كلمة المرور الجديدة 8 أحرف على الأقل، وليست طويلة جدا.", 429: WAIT }[status] ?? "لم تتغير كلمة المرور. حاول بعد قليل.";
  }
  redirect(home(await api<Me>("/me").catch(() => null)));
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

export async function rate(message: number, good: boolean | null) {
  try {
    await api(`/messages/${Number(message)}/feedback`, { method: "PUT", body: { good } });
    return true;
  } catch {
    return false;
  }
}

/** 204, or the status that says why not. */
async function onTicket(ticket: number, what: "open" | "pass" | "answer", body?: unknown) {
  try {
    await api(`/support/tickets/${Number(ticket)}/${what}`, { method: "POST", body });
    return 204;
  } catch (error) {
    return error instanceof ApiError ? error.status : 500;
  }
}

export const openTicket = async (ticket: number) => (await onTicket(ticket, "open")) === 204;
export const passTicket = async (ticket: number) => onTicket(ticket, "pass");
export const answerTicket = async (ticket: number, answer: string) => onTicket(ticket, "answer", { answer });

export async function setAvailable(available: boolean) {
  return api<DeskView>("/support/desk", { method: "PUT", body: { available } }).catch(() => null);
}

export async function searchLaws(query: string) {
  return api<Law[]>(`/support/laws?q=${encodeURIComponent(query)}`).catch(() => null);
}

/** The work of the admin. A text is the reason why it did not happen. */
async function manage<T>(path: string, method: string, body?: unknown): Promise<T | string> {
  try {
    const result = await api<T>(`/admin/team${path}`, { method, body });
    revalidatePath("/admin/team");
    return result;
  } catch (error) {
    const status = error instanceof ApiError ? error.status : 500;
    if (status === 401) redirect("/login");
    return { 409: "هذا الاسم مستخدم. اختر اسما آخر.", 422: "الاسم من 3 إلى 40 حرفا بدون مسافات.", 404: "لم يعد هذا الموظف موجودا." }[status] ?? "لم يتم ذلك. حاول بعد قليل.";
  }
}

export const addEmployee = async (name: string) => manage<FirstLogin>("", "POST", { name: name.trim() });
export const newPassword = async (id: string) => manage<FirstLogin>(`/${encodeURIComponent(id)}/password`, "POST");
export const setActive = async (id: string, active: boolean) => (await manage<undefined>(`/${encodeURIComponent(id)}`, "PUT", { active: Boolean(active) })) ?? "";

export type Saved = { ok: boolean; text: string } | undefined;

export async function saveProfile(_: Saved, form: FormData): Promise<Saved> {
  const profile = read(form);
  if (!profile) return { ok: false, text: "اكتب المبيعات رقما بالجنيه، مثل 800000." };
  try {
    await api("/profile", { method: "PUT", body: profile });
    return { ok: true, text: "حُفظت بياناتك." };
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) redirect("/login");
    if (error instanceof ApiError && error.status === 422) return { ok: false, text: "راجع البيانات: النشاط والمأمورية 80 حرفا على الأكثر، والتواريخ كاملة." };
    return { ok: false, text: "لم تُحفظ البيانات. حاول بعد قليل." };
  }
}

export async function deleteAccount(_: Saved, form: FormData): Promise<Saved> {
  try {
    await api("/me/delete", { method: "POST", body: { password: String(form.get("password") ?? "") } });
  } catch (error) {
    const status = error instanceof ApiError ? error.status : 500;
    if (status === 401) redirect("/login");
    return { ok: false, text: status === 403 || status === 422 ? "كلمة المرور غير صحيحة." : status === 429 ? WAIT : status === 409 ? "حسابات العمل لا تُحذف من هنا. توقفها الإدارة." : "لم يُحذف الحساب. حاول بعد قليل." };
  }
  (await cookies()).delete(COOKIE);
  redirect("/");
}

export async function deleteChat(id: string) {
  try {
    await api(`/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)) return false;
  }
  redirect("/chat");
}
