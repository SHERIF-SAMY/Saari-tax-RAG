import type { Metadata, Viewport } from "next";
import { Alexandria, IBM_Plex_Sans_Arabic, Noto_Naskh_Arabic } from "next/font/google";
import "./globals.css";

const display = Alexandria({ subsets: ["arabic", "latin"], weight: ["500", "700", "800"], variable: "--display" });
const text = IBM_Plex_Sans_Arabic({ subsets: ["arabic", "latin"], weight: ["400", "600", "700"], variable: "--text" });
const law = Noto_Naskh_Arabic({ subsets: ["arabic"], weight: ["400"], variable: "--law", preload: false });

export const metadata: Metadata = {
  title: { default: "ساري | اسأل عن الضرائب المصرية", template: "%s | ساري" },
  description: "إجابات عن الضرائب المصرية من نصوص القوانين، مع رقم المادة ونصها. مشروع مستقل، لا يتبع مصلحة الضرائب المصرية.",
};
export const viewport: Viewport = { themeColor: "#071F4D" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ar" dir="rtl" data-scroll-behavior="smooth" className={`${display.variable} ${text.variable} ${law.variable}`}>
      <body>{children}</body>
    </html>
  );
}
