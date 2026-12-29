import assert from "node:assert/strict";
import { test } from "node:test";
import { daysLeft, read, warning } from "../src/lib/profile.ts";

const form = (fields: Record<string, string | string[]>) => {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) for (const v of [value].flat()) data.append(name, v);
  return data;
};

test("a form becomes a profile, with Arabic digits and separators", () => {
  const profile = read(form({ use: "on", kind: "person", activity: "  بقالة ", sales: "٨٠٠٬٠٠٠", simplified: "yes", vat: "no", papers: ["card", "other"] }));
  assert.deepEqual(profile, { use: true, kind: "person", activity: "بقالة", sales: 800000, simplified: true, vat: false, office: null, card_until: null, register_until: null, papers: ["card"] });
});
test("what is not filled in is unknown, not no", () => {
  const empty = read(form({ simplified: "", kind: "" }))!;
  assert.deepEqual([empty.use, empty.kind, empty.sales, empty.simplified, empty.vat], [false, null, null, null, null]);
});
test("sales that are not a whole number are refused", () => {
  for (const sales of ["800 ألف", "1.5", "-3"]) assert.equal(read(form({ sales })), null, sales);
});
test("days are counted in Cairo", () => {
  assert.equal(daysLeft("2027-01-01", new Date("2026-12-30T22:30:00Z")), 1); // already the 31st in Cairo
  assert.equal(warning("البطاقة", "2027-01-01", new Date("2026-12-29T10:00:00Z")), "البطاقة: تنتهي الصلاحية بعد 3 أيام.");
  assert.equal(warning("البطاقة", "2027-12-01", new Date("2026-12-29T10:00:00Z")), "");
  assert.match(warning("البطاقة", "2026-12-28", new Date("2026-12-29T10:00:00Z")), /انتهت/);
});
