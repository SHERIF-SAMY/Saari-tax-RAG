// A question written before signing in waits in this tab until the chat opens. Not in the address: a question can hold private details.
const KEY = "saari:question";

export function keepDraft(question: string) {
  sessionStorage.setItem(KEY, question);
}

export function takeDraft(): string {
  const question = sessionStorage.getItem(KEY) ?? "";
  sessionStorage.removeItem(KEY);
  return question;
}
