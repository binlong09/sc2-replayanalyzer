import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "sc2ra - replay analyzer",
  description: "StarCraft 2 replay streams, macro findings, and game-flow charts",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <div className="wrap">
          <nav style={{ marginBottom: 4 }}>
            <Link href="/" style={{ fontWeight: 700 }}>
              sc2ra
            </Link>{" "}
            <span className="muted">replay analyzer</span>
          </nav>
          {children}
        </div>
      </body>
    </html>
  );
}
