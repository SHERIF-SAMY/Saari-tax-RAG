// Turn the plain text of an answer into something easy to read: the reply first, then short paragraphs or steps.
export type Block = { kind: "text"; text: string } | { kind: "steps"; items: string[] };

const STEP = /^\s*(?:[0-9٠-٩]+\s*[.)-]|[-*•])\s+/;
/** A sentence ends at a full stop or question mark; the [1] after it still belongs to it. */
const SENTENCE = /(?<=[.؟!?](?:\s*\[\d+\])*)\s+(?!\[)/;

export function layout(answer: string): { lead: string; blocks: Block[] } {
  const blocks: Block[] = [];
  let lead = "";
  for (const line of answer.split("\n").map((l) => l.trim()).filter(Boolean)) {
    if (STEP.test(line)) {
      const item = line.replace(STEP, "");
      const last = blocks.at(-1);
      if (last?.kind === "steps") last.items.push(item);
      else blocks.push({ kind: "steps", items: [item] });
      continue;
    }
    const sentences = line.split(SENTENCE);
    if (!lead && !blocks.length) lead = sentences.shift() ?? "";
    for (let i = 0; i < sentences.length; i += 2) blocks.push({ kind: "text", text: sentences.slice(i, i + 2).join(" ") });
  }
  return { lead, blocks };
}

/** "text [1][2] text" becomes ["text ", 1, 2, " text"]. */
export function withCites(text: string): (string | number)[] {
  return text.split(/(\[\d+\])/).filter(Boolean).map((part) => (/^\[\d+\]$/.test(part) ? Number(part.slice(1, -1)) : part));
}

/** 2025-08-12 is 12/8/2025, 2026-07 is 7/2026, 2016 stays. */
export function day(date: string): string {
  return date.split("-").reverse().map(Number).join("/");
}
