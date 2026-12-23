import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/lib/auth-context";
import { FavoritesProvider } from "@/lib/favorites-context";
import { WSProvider } from "@/lib/ws-context";
import { AppShell } from "@/components/layout/app-shell";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Cacique v2 - Night Stadium Analytics",
  description:
    "Plataforma de análisis de fútbol en vivo: partidos en tiempo real, Elo, probabilidades, estadísticas y equipos favoritos.",
  icons: {
    icon: "/images/cacique-logo.png",
    shortcut: "/images/cacique-logo.png",
    apple: "/images/cacique-logo.png",
  },
};

export const viewport: Viewport = {
  themeColor: "#060A11",
  width: "device-width",
  initialScale: 1,
  maximumScale: 5,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="min-h-screen bg-[#060A11] text-white flex flex-col">
        {/* Fondo global: estadio nocturno + overlay frío para contraste */}
        <div className="fixed inset-0 -z-10 pointer-events-none" aria-hidden="true">
          <img
            src="/images/hero-stadium.jfif"
            alt=""
            className="w-full h-full object-cover object-center pointer-events-none select-none blur-[2px] brightness-[0.6] saturate-[0.75] scale-105"
          />
          {/* Scrim frío */}
          <div className="absolute inset-0 bg-gradient-to-b from-slate-950/85 via-slate-950/70 to-slate-950/80" />
          {/* Vignette lateral para que el texto resalte en los bordes */}
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_30%,rgba(2,6,23,0.7)_100%)]" />
        </div>
        <FavoritesProvider>
          <AuthProvider>
            <WSProvider>
              <AppShell>{children}</AppShell>
            </WSProvider>
          </AuthProvider>
        </FavoritesProvider>
      </body>
    </html>
  );
}
