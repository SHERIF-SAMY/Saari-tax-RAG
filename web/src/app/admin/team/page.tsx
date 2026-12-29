import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Team } from "@/components/Team";
import { api, ApiError } from "@/lib/api";
import type { Me, TeamView } from "@/lib/types";

export const metadata: Metadata = { title: "خدمة العملاء" };

export default async function Page() {
  const [me, team] = await Promise.all([api<Me>("/me"), api<TeamView>("/admin/team")]).catch((error) => {
    if (error instanceof ApiError && error.status === 401) redirect("/login");
    if (error instanceof ApiError && error.status === 403) redirect("/chat");
    throw error;
  });
  return <Team name={me.name} team={team} />;
}
