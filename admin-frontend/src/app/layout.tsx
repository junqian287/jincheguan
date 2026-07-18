import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, Instrument_Serif } from "next/font/google";
import { Toaster } from "sonner";
import "./globals.css";
import { Providers } from "@/components/Providers";
import { AuthProvider } from "@/shared/auth";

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
  title: "云车管平台后台",
  description: "云车管平台管理员后台",
  applicationName: "云车管平台后台",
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
    >
      <body suppressHydrationWarning>
        <Providers>
          <AuthProvider>
            {children}
            <Toaster
              richColors
              position="top-right"
              toastOptions={{
                className: "font-sans",
                style: { borderRadius: "10px" },
              }}
            />
          </AuthProvider>
        </Providers>
      </body>
    </html>
  );
}
