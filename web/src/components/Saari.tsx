import Link from "next/link";
import s from "./Saari.module.css";

type Mood = "calm" | "searching" | "shy";

/** The robot lawyer. `shy` closes its eyes (a password is being typed), `searching` looks around. */
export function Robot({ mood = "calm", box = "0 0 200 200" }: { mood?: Mood; box?: string }) {
  return (
    <svg viewBox={box} aria-hidden="true" className={s.robot} data-mood={mood}>
      <path d="M22 200C22 160 56 140 100 140S178 160 178 200Z" fill="#1D69AD" />
      <path d="M56 148L70 140H130L144 148L114 200H86Z" fill="#0B2A63" />
      <path d="M74 142L100 190L126 142Z" fill="#fff" />
      <path d="M99 150L83 190L98 194ZM101 150L117 190L102 194Z" fill="#EEF5FC" stroke="#071F4D" strokeWidth="3" strokeLinejoin="round" />
      <path d="M100 34V18" stroke="#7DB7E8" strokeWidth="6" strokeLinecap="round" />
      <circle cx="100" cy="14" r="8" fill="#F8BB11" />
      <rect x="26" y="72" width="16" height="34" rx="8" fill="#7DB7E8" />
      <rect x="158" y="72" width="16" height="34" rx="8" fill="#7DB7E8" />
      <rect x="36" y="32" width="128" height="112" rx="42" fill="#fff" stroke="#071F4D" strokeWidth="5" />
      <rect x="50" y="54" width="100" height="66" rx="30" fill="#071F4D" />
      {mood === "shy" ? (
        <path d="M68 84Q77 92 87 84M113 84Q122 92 132 84" fill="none" stroke="#F8BB11" strokeWidth="6" strokeLinecap="round" />
      ) : (
        <g className={s.eyes} fill="#F8BB11">
          <rect x="71" y="72" width="13" height="21" rx="6.5" />
          <rect x="116" y="72" width="13" height="21" rx="6.5" />
        </g>
      )}
      <path d="M88 101Q100 111 112 101" fill="none" stroke="#fff" strokeWidth="5" strokeLinecap="round" />
    </svg>
  );
}

/** Its head stands out of a round base, as beside the page. */
export function Face({ size, mood }: { size: number; mood?: Mood }) {
  return (
    <span className={s.face} style={{ width: size, height: size * 1.18 }}>
      <Robot mood={mood} box="14 0 172 203" />
    </span>
  );
}

export function Logo({ light = false, size = 52 }: { light?: boolean; size?: number }) {
  return (
    <Link href="/" className={s.logo} data-light={light || undefined} aria-label="ساري، الصفحة الرئيسية">
      <span style={{ width: size }}><Robot /></span>
      <span className={s.name} style={{ fontSize: size * 0.47 }}>
        ساري<span lang="en" dir="ltr">Saari</span>
      </span>
    </Link>
  );
}
