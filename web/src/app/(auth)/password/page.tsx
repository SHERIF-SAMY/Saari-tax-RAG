import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { PasswordForm } from "@/components/PasswordForm";
import { api, ApiError } from "@/lib/api";
import type { Me } from "@/lib/types";

export const metadata: Metadata = { title: "كلمة المرور" };

export default async function Page() {
  const me = await api<Me>("/me").catch((error) => {
    if (error instanceof ApiError && error.status === 401) redirect("/login");
    throw error;
  });
  return <PasswordForm name={me.name} first={me.temporary} />;
}
