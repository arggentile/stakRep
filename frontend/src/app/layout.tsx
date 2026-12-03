import type { Metadata } from "next"
import "./globals.css"
import { Providers } from "./providers"
import { Nav } from "@/components/nav"

export const metadata: Metadata = {
  title: "Mini Blog",
  description: "Starter FastAPI + Next.js",
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body>
        <Providers>
          <Nav />
          <main className="mx-auto max-w-5xl px-4 py-8">{children}</main>
        </Providers>
      </body>
    </html>
  )
}
