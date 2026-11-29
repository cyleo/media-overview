import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

import { Sidebar } from "@/components/Sidebar";
import { PwaRegister } from "@/components/PwaRegister";

export const metadata: Metadata = {
  title: "Media Overview",
  description: "A self-hosted tracker for the media you own.",
  manifest: "/manifest.json",
  icons: { icon: "/logo.svg", apple: "/icon-192.png" }, // iOS ignores SVG touch icons
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased flex h-dvh overflow-hidden`}
      >
        <PwaRegister />
        <Sidebar />
        <main className="flex-1 overflow-y-auto relative px-6 pt-24 pb-28 md:p-10">
          {children}
        </main>
      </body>
    </html>
  );
}
