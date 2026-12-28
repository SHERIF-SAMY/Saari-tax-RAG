// A picture of the links between the laws. The full map, built from the data, is docs/index.html.
const LINES =
  "M464 212L530 266M324 420L209 444M446 315L530 266M512 387L620 416M185 116L144 50M337 487L322 550M429 390L324 420M429 390L446 315M429 390L512 387M354 85L311 151M416 102L311 151M439 151L311 151M439 151L464 212M323 223L311 151M323 223L464 212M323 223L335 290M213 308L335 290M337 487L324 420M446 315L335 290M282 94L311 151M60 116L185 116M213 308L335 290M367 359L335 290M367 359L512 387M367 359L324 420M361 219L311 151M361 219L335 290M361 219L464 212M367 359L335 290M311 151L185 116";
const EXTENDED = "M197 170L311 151";
const DOTS: [number, number, number, string][] = [
  [530, 266, 9, "#7DB7E8"],
  [620, 416, 8, "#7DB7E8"],
  [209, 444, 8, "#7DB7E8"],
  [322, 550, 8, "#7DB7E8"],
  [144, 50, 8, "#7DB7E8"],
  [311, 151, 20, "#F8BB11"],
  [335, 290, 14, "#fff"],
  [464, 212, 13, "#fff"],
  [446, 315, 11, "#fff"],
  [512, 387, 11, "#fff"],
  [324, 420, 13, "#fff"],
  [185, 116, 11, "#7DB7E8"],
  [197, 170, 8, "#F8BB11"],
  [213, 308, 8, "#7DB7E8"],
  [429, 390, 11, "#7DB7E8"],
  [337, 487, 9, "#7DB7E8"],
  [60, 116, 8, "#7DB7E8"],
  [439, 151, 9, "#7DB7E8"],
  [323, 223, 11, "#7DB7E8"],
  [282, 94, 8, "#7DB7E8"],
  [361, 219, 11, "#7DB7E8"],
  [354, 85, 8, "#7DB7E8"],
  [416, 102, 8, "#7DB7E8"],
  [367, 359, 11, "#7DB7E8"],
];
const NAMES: [number, number, string][] = [
  [197, 154, "قرار 167/2025"],
  [311, 124, "قانون 5/2025"],
  [446, 296, "قانون 150/2026"],
  [335, 268, "قانون 6/2025"],
  [512, 368, "قانون 151/2026"],
  [324, 399, "قانون 149/2026"],
  [464, 191, "قانون 7/2025"],
];

export function LawGraph({ names = false, className }: { names?: boolean; className?: string }) {
  return (
    <svg viewBox="0 0 680 600" preserveAspectRatio={names ? undefined : "xMidYMid slice"} className={className} {...(names ? { role: "img", "aria-label": "القوانين في ساري والروابط بينها" } : { "aria-hidden": true })}>
      <path d={LINES} stroke="#3A62A0" strokeWidth="1.6" />
      <path d={EXTENDED} stroke="#F8BB11" strokeWidth="4" />
      {DOTS.map(([x, y, r, fill]) => <circle key={`${x},${y}`} cx={x} cy={y} r={r} fill={fill} />)}
      {names && NAMES.map(([x, y, name]) => (
        <text key={name} x={x} y={y} textAnchor="middle" fill="#fff" stroke="#071F4D" strokeWidth="5" paintOrder="stroke" fontSize="16" fontWeight="600">{name}</text>
      ))}
    </svg>
  );
}
