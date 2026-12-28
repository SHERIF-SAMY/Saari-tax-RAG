import { cookies } from "next/headers";
import Link from "next/link";
import { AskBox, Sample } from "@/components/AskBox";
import { Dock } from "@/components/Dock";
import { LawGraph } from "@/components/LawGraph";
import { Logo } from "@/components/Saari";
import { COOKIE } from "@/lib/api";
import s from "./page.module.css";

const MAP = "https://sherif-samy.github.io/Saari-tax-RAG/";
const STEPS = [
  ["اكتب سؤالك بكلامك", "بالعامية أو الفصحى أو الإنجليزية. لا تحتاج إلى معرفة اسم القانون أو رقمه."],
  ["يبحث ساري في النصوص", "يجد المادة، ثم يتتبع القرارات التي عدّلتها أو مدّت ميعادها."],
  ["تقرأ الإجابة ودليلها", "كل معلومة معها رقم المادة ونصها. وإن لم يجد إجابة، يعتذر ويعرض تحويلك إلى موظف."],
];
const QUESTIONS = [
  ["مبيعاتي 600 ألف في السنة، هدفع كام؟", "الشرائح والدفاتر والتسجيل"],
  ["بعت شقة ورثتها، عليا ضريبة؟", "السعر والميعاد وطريقة السداد"],
  ["How long is a temporary tax card valid?", "Answers in English, with the Arabic text"],
];

export default async function Home() {
  const signedIn = (await cookies()).has(COOKIE);
  return (
    <div className={s.page}>
      <Dock />
      <main>
        <section className={s.hero} data-say="top">
          <header className={s.bar}>
            <Logo light size={58} />
            <nav aria-label="القائمة">
              <a href={MAP}>خريطة القوانين</a>
              {signedIn ? (
                <Link href="/chat" className="button light">محادثاتي</Link>
              ) : (
                <>
                  <Link href="/login">تسجيل الدخول</Link>
                  <Link href="/register" className="button light">أنشئ حسابا</Link>
                </>
              )}
            </nav>
          </header>
          <div className={`${s.in} ${s.top}`}>
            <h1>اسأل عن الضرائب، واقرأ المادة التي تجيبك</h1>
            <p>يجيبك ساري من القانون الساري اليوم، ويعتذر حين لا يجد الإجابة في مصادره.</p>
            <AskBox className={s.ask} />
            <dl className={s.example}>
              <div><dt>السؤال</dt><dd>بعت شقة ورثتها بـ 3 مليون جنيه، عليا ضريبة؟</dd></div>
              <div><dt>الإجابة</dt><dd>نعم، 2.5% من ثمن البيع، أي حوالي 75,000 جنيه.</dd></div>
              <div><dt>الدليل</dt><dd>قانون 91/2005، مادة (42)، بعد تعديلها في 2026.</dd></div>
            </dl>
          </div>
        </section>
        <section className={s.in} data-say="how">
          <h2>من سؤالك إلى نص القانون</h2>
          <ol className={s.steps}>
            {STEPS.map(([title, text], i) => (
              <li key={title}><b>{i + 1}</b><h3>{title}</h3><p>{text}</p></li>
            ))}
          </ol>
        </section>
        <section className={s.pale} data-say="questions">
          <div className={s.in}>
            <h2>أسئلة يجيب عنها ساري</h2>
            <div className={s.questions}>{QUESTIONS.map(([q, t]) => <Sample key={q} question={q} topic={t} />)}</div>
          </div>
        </section>
        <section className={s.hero} data-say="map">
          <div className={`${s.in} ${s.map}`}>
            <div>
              <h2>القوانين مرتبطة ببعضها، وساري يعرف كيف</h2>
              <p>قانون 5/2025 حدد ميعادا، ثم مدّه قرار 167/2025. على الخريطة ترى كل قانون، ومن عدّله، ومن شرحه.</p>
              <a href={MAP} className="button light">افتح خريطة القوانين</a>
            </div>
            <LawGraph names />
          </div>
        </section>
      </main>
      <footer className={`${s.in} ${s.foot}`}>إجابات ساري استرشادية، وليست رأيا رسميا. مشروع مستقل، لا يتبع مصلحة الضرائب المصرية.</footer>
    </div>
  );
}
