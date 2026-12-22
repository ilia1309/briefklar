import type { Metadata } from "next";
import { Geist } from "next/font/google";
import Link from "next/link";
import "./globals.css";
import { LanguagePicker } from "@/components/LanguagePicker";
import { LangProvider, T } from "@/lib/i18n";
import { APP_NAME } from "@/lib/config";

const geist = Geist({ variable: "--font-geist-sans", subsets: ["latin", "cyrillic"] });

export const metadata: Metadata = {
  title: { default: APP_NAME, template: `%s · ${APP_NAME}` },
  description: "Understand official letters from any country in your language and reply to them.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geist.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col bg-slate-50 text-slate-900">
       <LangProvider>
        <header className="border-b border-slate-200 bg-white">
          <nav className="mx-auto flex max-w-3xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 text-sm">
            <Link href="/" className="text-lg font-bold text-blue-800">{APP_NAME}</Link>
            <Link href="/" className="ms-auto hover:underline"><T k="navExplain" /></Link>
            <Link href="/templates" className="hover:underline"><T k="navWrite" /></Link>
            <LanguagePicker />
          </nav>
        </header>
        <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-6 sm:py-10">{children}</main>
        <footer className="border-t border-slate-200 bg-white">
          <div className="mx-auto flex max-w-3xl flex-wrap gap-4 px-4 py-4 text-xs text-slate-500">
            <span><T k="footer" /></span>
            <Link href="/impressum" className="ms-auto hover:underline">Impressum</Link>
            <Link href="/datenschutz" className="hover:underline">Datenschutz</Link>
          </div>
        </footer>
       </LangProvider>
      </body>
    </html>
  );
}
