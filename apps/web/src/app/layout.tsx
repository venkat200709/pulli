import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { cookies } from "next/headers";
import type { ReactNode } from "react";
import { nobody } from "@/api/client";
import { readMe } from "@/api/server";
import { MeProvider } from "@/components/me";
import "./globals.css";

const anek = localFont({
  src: "../../node_modules/@fontsource-variable/anek-latin/files/anek-latin-latin-wdth-normal.woff2",
  variable: "--font-anek",
  weight: "100 800",
  declarations: [{ prop: "font-stretch", value: "75% 125%" }],
  adjustFontFallback: false,
});

const martian = localFont({
  src: "../../node_modules/@fontsource-variable/martian-mono/files/martian-mono-latin-wdth-normal.woff2",
  variable: "--font-martian",
  weight: "100 800",
  declarations: [{ prop: "font-stretch", value: "75% 112.5%" }],
  preload: false,
});

export const metadata: Metadata = {
  title: { default: "Pulli", template: "%s, Pulli" },
  description:
    "Turns a plain-English request into AWS Terraform that passes the CIS checks that apply to it.",
};

export const viewport: Viewport = {
  themeColor: "#00343a",
};

export default async function Layout({ children }: { children: ReactNode }) {
  const [kept, me] = await Promise.all([cookies(), readMe().catch(() => nobody)]);
  const theme = kept.get("theme")?.value;
  const chosen = theme === "light" || theme === "dark" ? theme : undefined;
  return (
    <html lang="en" data-theme={chosen} className={`${anek.variable} ${martian.variable}`}>
      <body>
        <MeProvider me={me}>{children}</MeProvider>
      </body>
    </html>
  );
}
