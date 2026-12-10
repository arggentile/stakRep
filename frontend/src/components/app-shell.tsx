"use client"

import { useEffect } from "react"
import { usePathname } from "next/navigation"
import { useAuth } from "@/stores/auth"
import { AppBreadcrumbs } from "@/components/app-breadcrumbs"
import { AppSidebar } from "@/components/app-sidebar"
import { BusquedaRapida } from "@/components/busqueda-rapida"
import { Separator } from "@/components/ui/separator"
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar"

/** Pantallas que ocupan toda la ventana, sin barra lateral (auth y editor ONLYOFFICE). */
function esPantallaCompleta(pathname: string): boolean {
  return (
    pathname === "/login" ||
    pathname === "/register" ||
    /^\/escritos\/[^/]+\/redactar\/?$/.test(pathname)
  )
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const hydrate = useAuth((s) => s.hydrate)

  useEffect(() => {
    hydrate()
  }, [hydrate])

  if (pathname === "/login" || pathname === "/register") {
    return (
      <main className="flex min-h-full items-center justify-center bg-gradient-to-br from-indigo-50 via-background to-violet-50 px-4 py-12">
        <div className="w-full max-w-sm rounded-2xl border bg-card p-8 shadow-suave">{children}</div>
      </main>
    )
  }
  if (esPantallaCompleta(pathname)) return <>{children}</>

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-2 border-b bg-background/80 px-4 backdrop-blur-md">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-2 h-4" />
          <AppBreadcrumbs />
          <div className="ml-auto">
            <BusquedaRapida />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-8 md:px-8 lg:px-10">{children}</main>
      </SidebarInset>
    </SidebarProvider>
  )
}
