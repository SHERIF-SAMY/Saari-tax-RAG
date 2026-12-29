import { withCites } from "./answer.ts";

/** One, two, 3 to 10, and more take different words in Arabic. */
function count(n: number, one: string, two: string, few: string, many: string) {
  return n === 1 ? one : n === 2 ? two : `${n} ${n % 100 >= 3 && n % 100 <= 10 ? few : many}`;
}

export function span(minutes: number) {
  if (minutes < 1) return "أقل من دقيقة";
  if (minutes < 60) return count(minutes, "دقيقة", "دقيقتين", "دقائق", "دقيقة");
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return count(hours, "ساعة", "ساعتين", "ساعات", "ساعة");
  return count(Math.floor(hours / 24), "يوم", "يومين", "أيام", "يوما");
}

export function waited(minutes: number) {
  return minutes < 1 ? "وصل الآن" : `ينتظر منذ ${span(minutes)}`;
}

export function questions(n: number) {
  return n === 0 ? "لا توجد أسئلة" : count(n, "سؤال واحد", "سؤالان", "أسئلة", "سؤالا");
}

/** The answer of Saari without its source numbers: the employee sees no list of sources beside it. */
export function plain(answer: string) {
  return withCites(answer).filter((part) => typeof part === "string").join("").replace(/ +([.،؛])/g, "$1").trim();
}

export function withReference(draft: string, cite: string) {
  return draft.includes(cite) ? draft : `${draft.trimEnd()}${draft.trim() ? "\n" : ""}المرجع: ${cite}`;
}
