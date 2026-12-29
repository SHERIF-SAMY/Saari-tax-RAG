import assert from "node:assert/strict";
import { test } from "node:test";
import { plain, questions, waited, withReference } from "../src/lib/desk.ts";

test("a wait is said in correct Arabic", () => {
  const said = [0, 1, 2, 5, 18, 60, 130, 60 * 11, 60 * 49].map(waited);
  assert.deepEqual(said, ["وصل الآن", "ينتظر منذ دقيقة", "ينتظر منذ دقيقتين", "ينتظر منذ 5 دقائق", "ينتظر منذ 18 دقيقة",
    "ينتظر منذ ساعة", "ينتظر منذ ساعتين", "ينتظر منذ 11 ساعة", "ينتظر منذ يومين"]);
  assert.deepEqual([0, 1, 2, 4, 12].map(questions), ["لا توجد أسئلة", "سؤال واحد", "سؤالان", "4 أسئلة", "12 سؤالا"]);
});

test("source numbers are left out of what the employee reads", () => {
  assert.equal(plain("لا تذكر المصادر الخطوات [1]. راجع المأمورية [2]."), "لا تذكر المصادر الخطوات. راجع المأمورية.");
});

test("a reference is added once, under what is written", () => {
  const once = withReference("نعم، يجوز.", "قانون 6/2025، مادة (10)");
  assert.equal(once, "نعم، يجوز.\nالمرجع: قانون 6/2025، مادة (10)");
  assert.equal(withReference(once, "قانون 6/2025، مادة (10)"), once);
  assert.equal(withReference("", "أ"), "المرجع: أ");
});
