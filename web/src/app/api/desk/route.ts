import { api, ApiError } from "@/lib/api";
import type { DeskView } from "@/lib/types";

/** The employee's screen asks this every few seconds. It is a route and not an action, so it never waits behind a reply that is being sent. */
export async function GET() {
  try {
    return Response.json(await api<DeskView>("/support/desk"));
  } catch (error) {
    return new Response(null, { status: error instanceof ApiError ? error.status : 500 });
  }
}
