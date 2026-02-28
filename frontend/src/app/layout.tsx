import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import type { Metadata } from "next";

import { ThemeProvider } from "@/components/theme/ThemeProvider";

import { Providers } from "./providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "FullRestore - Natural Language to Infrastructure",
  description:
    "Deploy applications to production in under 5 minutes. Connect your repo, describe what you want, and watch your infrastructure come alive.",
  keywords: ["devops", "deployment", "terraform", "infrastructure", "automation", "AI"],
  openGraph: {
    title: "FullRestore - Natural Language to Infrastructure",
    description: "Deploy to production in under 5 minutes. No DevOps knowledge required.",
    type: "website",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={`${GeistSans.variable} ${GeistMono.variable} font-sans antialiased`}>
        <ThemeProvider defaultTheme="light" storageKey="fullrestore-theme">
          <Providers>{children}</Providers>
        </ThemeProvider>
      </body>
    </html>
  );
}
