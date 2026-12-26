import type { Metadata, Viewport } from "next";
import { Federo, Old_Standard_TT } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";
import { Brand, Nav } from "@/components/nav";
import { site } from "@/site.config";
import "./globals.css";

/** Only for the name. */
const federo = Federo({ subsets: ["latin"], weight: "400", variable: "--f-name", display: "block" });
const old = Old_Standard_TT({ subsets: ["latin"], weight: ["400", "700"], style: ["normal", "italic"], variable: "--f-old"});

const description = "Clinical images that appear in more than one published case report, with both papers side by side.";
export const metadata: Metadata = {
  metadataBase: new URL(site.url),
  title: { default: site.name, template: `%s | ${site.name}` },
  description,
  openGraph: { type: "website", siteName: site.name, description, images: [{ url: "/og.png", width: 1200, height: 630, alt: "An open book with one page being turned" }] },
  twitter: { card: "summary_large_image" },
  robots: site.allowSearchEngines ? undefined : { index: false, follow: false },
};
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${old.variable} ${federo.variable}`}>
      <body className="flex min-h-dvh flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-ink focus:p-3 focus:text-on-ink">Skip to content</a>
        <header className="z-30 bg-paper sm:sticky sm:top-0"><div className="wrap flex flex-wrap items-center justify-between gap-x-8 py-2 sm:h-16"><Brand /><Nav /></div></header>
        <main id="main" tabIndex={-1} className="flex-1 outline-none">{children}</main>
        <footer className="wrap mt-section py-block text-center text-small text-mute">
          <p>{site.name} compares published images. It makes no finding of misconduct. <Link className="link" href="/corrections">Corrections and removal</Link> <a className="link" href={site.contact} rel="noopener">Contact us</a></p>
        </footer>
      </body>
    </html>
  );
}
