import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Toaster } from "@/components/ui/toaster";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "VRC-SCALP v1.9.9 — پیپر-لایو روی داده واقعی",
  description: "موتور اسکالپ فیوچرز روی فید واقعی Bybit BTCUSDT با حساب پیپر ۱۰,۰۰۰ دلاری، براکت TP/SL کامل، ۴ ضعف بحرانی رفع‌شده و گزارش صادقانه اقتصاد واقعی.",
  keywords: ["Z.ai", "Next.js", "TypeScript", "Tailwind CSS", "shadcn/ui", "AI development", "React"],
  authors: [{ name: "Z.ai Team" }],
  icons: {
    icon: "https://z-cdn.chatglm.cn/z-ai/static/logo.svg",
  },
  openGraph: {
    title: "VRC-SCALP v1.9.9 — پیپر-لایو روی داده واقعی",
    description: "موتور اسکالپ فیوچرز — فید زنده واقعی، حساب پیپر $10k، ضعف‌یابی و تقویت با داده واقعی.",
    url: "https://chat.z.ai",
    siteName: "Z.ai",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "VRC-SCALP v1.9.9 — پیپر-لایو روی داده واقعی",
    description: "موتور اسکالپ فیوچرز — فید زنده واقعی، حساب پیپر $10k.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="fa" dir="rtl" suppressHydrationWarning>
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased bg-background text-foreground`}
      >
        {children}
        <Toaster />
      </body>
    </html>
  );
}
