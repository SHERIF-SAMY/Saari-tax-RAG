import assert from "node:assert/strict";
import { test } from "node:test";
import { day, layout, withCites } from "../src/lib/answer.ts";

test("the first sentence leads, with its source", () => {
  const { lead, blocks } = layout("لا، انتهى الميعاد في 12/8/2025. [1] كانت المدة ثلاثة أشهر. ثم مُدّت [2]. هناك بديل.");
  assert.equal(lead, "لا، انتهى الميعاد في 12/8/2025. [1]");
  assert.deepEqual(blocks, [{ kind: "text", text: "كانت المدة ثلاثة أشهر. ثم مُدّت [2]." }, { kind: "text", text: "هناك بديل." }]);
});

test("a decimal number does not end a sentence", () => {
  assert.equal(layout("الضريبة 2.5% من الثمن [1]. وتُسدد خلال 30 يوما.").lead, "الضريبة 2.5% من الثمن [1].");
});

test("numbered lines become one list of steps", () => {
  const { lead, blocks } = layout("قدّم طلب تعديل.\n1. جهّز العقد [3]\n2. قدّم الطلب\nوتابع الرد.");
  assert.equal(lead, "قدّم طلب تعديل.");
  assert.deepEqual(blocks, [{ kind: "steps", items: ["جهّز العقد [3]", "قدّم الطلب"] }, { kind: "text", text: "وتابع الرد." }]);
});

test("nothing of an answer is lost", () => {
  const answer = "Yes [1][2]. It is 8 months. Renew it! Where? At the office.";
  const { lead, blocks } = layout(answer);
  assert.equal([lead, ...blocks.map((b) => (b.kind === "text" ? b.text : b.items.join(" ")))].join(" "), answer);
});

test("source numbers and dates", () => {
  assert.deepEqual(withCites("نعم [1][2] خلال شهر"), ["نعم ", 1, 2, " خلال شهر"]);
  assert.deepEqual(["2025-08-12", "2026-07", "2016"].map(day), ["12/8/2025", "7/2026", "2016"]);
});
