import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "OpenOnco — Research Prototype",
  description: "Local-first research platform for blood-cancer screening research.",
};

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/cbc", label: "CBC Analysis" },
  { href: "/imaging", label: "Blood Smear Imaging" },
  { href: "/history", label: "History" },
  { href: "/models", label: "Models" },
];

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">
        <div
          role="note"
          className="border-b border-amber-300 bg-amber-50 px-4 py-1.5 text-center text-xs font-medium text-amber-900"
        >
          Research Prototype — Not for Clinical Diagnosis — Do Not Upload Real Patient Data
        </div>
        <header className="border-b border-slate-200 bg-white">
          <nav className="mx-auto flex max-w-5xl items-center gap-6 px-4 py-3 text-sm">
            <span className="font-semibold tracking-tight text-slate-900">OpenOnco</span>
            {NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="text-slate-600 hover:text-slate-900"
              >
                {item.label}
              </Link>
            ))}
          </nav>
        </header>
        <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8">{children}</main>
      </body>
    </html>
  );
}
