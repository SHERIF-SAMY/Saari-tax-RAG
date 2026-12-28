import Link from "next/link";

export default function NotFound() {
  return (
    <main className="notice">
      <h1>هذه الصفحة غير موجودة</h1>
      <p>ربما حُذفت المحادثة، أو في العنوان خطأ.</p>
      <Link href="/" className="button">الصفحة الرئيسية</Link>
    </main>
  );
}
