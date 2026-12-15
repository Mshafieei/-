import type { Metadata, Viewport } from 'next';
import 'vazirmatn/Vazirmatn-font-face.css';
import './globals.css';

export const metadata: Metadata = {
  title: 'انِئاد — اتاق فرمانِ درایو-لایو کاغذی',
  description: 'داشبورد زنده‌ی موتور کاغذی انِئاد: نه بات، کندل‌های واقعی ۱دقیقه‌ای، حساب کاغذی — بدون سفارش واقعی',
};

export const viewport: Viewport = {
  themeColor: '#060a14',
  width: 'device-width',
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fa" dir="rtl">
      <body className="bg-bg font-sans text-ink antialiased">{children}</body>
    </html>
  );
}
