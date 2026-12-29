import type { Paper, Profile } from "./types";

/** What the official guide of services asks for when an activity is registered or its data changes. */
export const PAPERS: [Paper, string][] = [
  ["identity", "بطاقة الرقم القومي أو جواز السفر"],
  ["premises", "عقد الإيجار أو التمليك"],
  ["register", "السجل التجاري"],
  ["card", "البطاقة الضريبية"],
  ["authorization", "توكيل أو تفويض مصدق من البنك"],
  ["contract", "عقد الشركة أو قرار التأسيس"],
  ["trade_card", "البطاقة الاستيرادية أو التصديرية"],
  ["syndicate", "القيد في النقابة"],
];

const latin = (text: string) => text.replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)));

/** The form as the API wants it. null: the sales are not a number. */
export function read(form: FormData): Profile | null {
  const text = (name: string) => String(form.get(name) ?? "").trim() || null;
  const choice = (name: string) => ({ yes: true, no: false })[String(form.get(name))] ?? null;
  const sales = text("sales") && latin(text("sales")!).replace(/[\s,٬،]/g, "");
  if (sales && !/^\d{1,12}$/.test(sales)) return null;
  const kind = text("kind");
  return {
    use: form.get("use") === "on",
    kind: kind === "person" || kind === "company" ? kind : null,
    activity: text("activity"),
    sales: sales ? Number(sales) : null,
    simplified: choice("simplified"),
    vat: choice("vat"),
    office: text("office"),
    card_until: text("card_until"),
    register_until: text("register_until"),
    papers: PAPERS.map(([key]) => key).filter((key) => form.getAll("papers").includes(key)),
  };
}

/** Whole days from today in Cairo to a date such as 2027-03-15. Negative when it has passed. */
export function daysLeft(date: string, now = new Date()) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Cairo" }).format(now);
  return Math.round((Date.parse(date) - Date.parse(today)) / 86_400_000);
}

/** The warning about a document that ends within 90 days, or has ended. */
export function warning(name: string, date: string | null, now = new Date()) {
  if (!date) return "";
  const left = daysLeft(date, now);
  if (left > 90) return "";
  if (left < 0) return `${name}: انتهت الصلاحية.`;
  if (left === 0) return `${name}: تنتهي الصلاحية اليوم.`;
  return `${name}: تنتهي الصلاحية بعد ${left === 1 ? "يوم واحد" : left === 2 ? "يومين" : left <= 10 ? `${left} أيام` : `${left} يوما`}.`;
}
