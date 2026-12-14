import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Toaster } from "sonner";

export const metadata: Metadata = {
  title: "Sanyam Experimental · Nifty Options Terminal",
  description: "Sanyam Experimental is the isolated lab build of the disciplined Nifty 50 options terminal for paper trading and decision support. One clear call, one chart, one risk plan. No real order execution.",
};

export const viewport: Viewport = {
  themeColor: "#08080a",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="h-full">
      <body className="min-h-full">
        {children}
        <Toaster
          theme="dark"
          position="bottom-right"
          toastOptions={{
            style: {
              background: "#111114",
              border: "1px solid #3a3a45",
              color: "#f7f7f8",
              fontSize: "12px",
              borderRadius: "10px",
            },
          }}
        />
      </body>
    </html>
  );
}
