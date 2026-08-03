import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, Instrument_Serif } from "next/font/google";
import "material-symbols/rounded.css";
import "./globals.css";
import { Providers } from "@/shared/layout";
import { Toaster } from "sonner";

const geistSans = Geist({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-sans",
});

const geistMono = Geist_Mono({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-mono",
});

const instrumentSerif = Instrument_Serif({
  subsets: ["latin"],
  weight: "400",
  style: ["normal", "italic"],
  display: "swap",
  variable: "--font-display",
});

export const metadata: Metadata = {
  title: "云车管",
  description: "云车管电动车门店经营系统",
  applicationName: "云车管",
  manifest: "/manifest.webmanifest",
  appleWebApp: {
    capable: true,
    title: "云车管",
    statusBarStyle: "default",
  },
  formatDetection: {
    telephone: false,
  },
};

export const viewport: Viewport = {
  themeColor: "#16181d",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="zh-CN"
      className={`${geistSans.variable} ${geistMono.variable} ${instrumentSerif.variable}`}
      data-scroll-behavior="smooth"
    >
      <body suppressHydrationWarning>
        <Providers>
          {children}
          <Toaster
            richColors
            position="top-right"
            toastOptions={{
              className: "font-sans",
              style: { borderRadius: "10px" },
            }}
          />
        </Providers>
      </body>
    </html>
  );
}
