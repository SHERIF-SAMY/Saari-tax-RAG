// The shapes the Saari API sends. See saari/api.py.
export type Deadline = { action: string; opens: string; closes: string; state: "open" | "closed" | "not open yet" };
export type Citation = { n: number; cite: string; pages: number[]; quotes: string[]; effective: string | null; issued: string | null; deadlines: Deadline[] };
export type Session = { id: string; title: string; created_at: string };
export type Action = "answer" | "partial" | "clarify" | "decline" | "small_talk" | "unavailable";
export type Answer = { message: number; action: Action; answer: string; citations: Citation[]; offer_support: boolean; suggestions: string[] };
export type Message = { id: number; question: string; action: Action; answer: string; citations: Citation[]; handoff: number | null; support_answer: string | null; good: boolean | null };

/** What the chat shows of one reply, whether it has just come or is read from an old chat. */
export type Reply = { id: number; action: Action; answer: string; citations: Citation[]; ticket: number | null; supportAnswer: string | null; good: boolean | null };

export type Paper = "identity" | "premises" | "register" | "card" | "authorization" | "contract" | "trade_card" | "syndicate";
/** Everything is optional. saari/profiles.py says what the model may read. */
export type Profile = {
  use: boolean;
  kind: "person" | "company" | null;
  activity: string | null;
  sales: number | null;
  simplified: boolean | null;
  vat: boolean | null;
  office: string | null;
  card_until: string | null;
  register_until: string | null;
  papers: Paper[];
};
