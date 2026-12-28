import "server-only";
import { cookies, headers } from "next/headers";

const BASE = process.env.SAARI_API ?? "http://127.0.0.1:8000";
export const COOKIE = "saari_session";

export class ApiError extends Error {
  constructor(public status: number) {
    super(`the Saari API answered ${status}`);
  }
}

/** Call the Saari API as the signed-in user. The token stays in an httpOnly cookie, so no script in the page can read it. */
export async function api<T>(path: string, init: { method?: string; body?: unknown; seconds?: number } = {}): Promise<T> {
  const token = (await cookies()).get(COOKIE)?.value;
  const from = (await headers()).get("x-forwarded-for"); // the API limits sign ins per address: without this, all visitors look like one
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      method: init.method ?? "GET",
      headers: {
        ...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(from ? { "X-Forwarded-For": from } : {}),
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      cache: "no-store",
      signal: AbortSignal.timeout((init.seconds ?? 15) * 1000),
    });
  } catch {
    throw new ApiError(503); // the API is down or too slow
  }
  if (!response.ok) throw new ApiError(response.status);
  return (response.status === 204 ? undefined : await response.json()) as T;
}
