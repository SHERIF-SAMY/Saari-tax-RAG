import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Desk } from "@/components/Desk";
import { api, ApiError } from "@/lib/api";
import type { Answered, DeskView, Me } from "@/lib/types";

export const metadata: Metadata = { title: "أسئلتي" };

export default async function Page() {
  const load = () => Promise.all([api<Me>("/me"), api<DeskView>("/support/desk"), api<Answered[]>("/support/answered")]);
  const [me, desk, answered] = await load().catch((error) => {
    if (error instanceof ApiError && error.status === 401) redirect("/login");
    if (error instanceof ApiError && error.status === 403) redirect("/chat");
    throw error;
  });
  return <Desk name={me.name} first={desk} answered={answered} />;
}
