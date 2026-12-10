"use client"

import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import {
  ArrowRightLeft,
  ChevronsUpDown,
  FileSignature,
  FileText,
  FolderOpen,
  ListChecks,
  Landmark,
  LogIn,
  LogOut,
  Newspaper,
  Plus,
  Scale,
  ShieldCheck,
  Tags,
  type LucideIcon,
} from "lucide-react"
import { useUsuarioActual } from "@/lib/use-usuario-actual"
import { useAuth } from "@/stores/auth"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
} from "@/components/ui/sidebar"

interface Item {
  titulo: string
  href: string
  icono: LucideIcon
  /** Prefijo de ruta que marca el ítem como activo (por defecto, `href`). */
  activoEn?: string
  soloConSesion?: boolean
  soloAdmin?: boolean
}

const secciones: { titulo: string; items: Item[] }[] = [
  {
    titulo: "Trámite",
    items: [
      { titulo: "Expedientes", href: "/expedientes", icono: FolderOpen },
      { titulo: "Movimientos", href: "/movimientos", icono: ArrowRightLeft },
      { titulo: "Escritos", href: "/escritos", icono: FileText },
      { titulo: "Firma digital", href: "/firma", icono: FileSignature },
    ],
  },
  {
    titulo: "PUMA",
    items: [
      {
        titulo: "Mis expedientes en PUMA",
        href: "/puma/mis-expedientes",
        icono: Landmark,
        activoEn: "/puma",
      },
    ],
  },
  {
    titulo: "Blog",
    items: [
      { titulo: "Posts", href: "/", icono: Newspaper },
      { titulo: "Nuevo post", href: "/posts/new", icono: Plus, soloConSesion: true },
    ],
  },
  {
    titulo: "Administración",
    items: [
      { titulo: "Temáticas", href: "/admin/tematicas", icono: Tags, soloAdmin: true },
      {
        titulo: "Criterios de actuación",
        href: "/admin/criterios-actuacion",
        icono: ListChecks,
        soloAdmin: true,
      },
      { titulo: "Auditoría", href: "/admin/audit", icono: ShieldCheck, soloAdmin: true },
    ],
  },
]

function estaActivo(pathname: string, item: Item): boolean {
  const base = item.activoEn ?? item.href
  if (base === "/") {
    return pathname === "/" || (pathname.startsWith("/posts/") && pathname !== "/posts/new")
  }
  return pathname === base || pathname.startsWith(base + "/")
}

function iniciales(nombre?: string): string {
  if (!nombre) return "?"
  return nombre
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join("")
}

export function AppSidebar() {
  const pathname = usePathname()
  const router = useRouter()
  const { token, logout } = useAuth()

  const { data: user } = useUsuarioActual()

  const salir = () => {
    logout()
    router.push("/login")
  }

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" asChild>
              <Link href="/expedientes">
                <div className="flex aspect-square size-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow-sm">
                  <Scale className="size-4" />
                </div>
                <div className="grid flex-1 text-left leading-tight">
                  <span className="truncate text-base font-bold text-foreground">
                    Gestión judicial
                  </span>
                  <span className="truncate text-xs text-sidebar-foreground/70">
                    Expedientes y escritos
                  </span>
                </div>
              </Link>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>

      <SidebarContent>
        {secciones.map((seccion) => {
          const items = seccion.items.filter(
            (i) => (!i.soloConSesion || token) && (!i.soloAdmin || user?.is_admin),
          )
          if (items.length === 0) return null
          return (
            <SidebarGroup key={seccion.titulo}>
              <SidebarGroupLabel className="text-[11px] font-semibold uppercase tracking-wider text-sidebar-foreground/60">
                {seccion.titulo}
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {items.map((item) => (
                    <SidebarMenuItem key={item.href}>
                      <SidebarMenuButton
                        asChild
                        tooltip={item.titulo}
                        isActive={estaActivo(pathname, item)}
                      >
                        <Link href={item.href}>
                          <item.icono />
                          <span>{item.titulo}</span>
                        </Link>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  ))}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>
          )
        })}
      </SidebarContent>

      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            {token ? (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <SidebarMenuButton
                    size="lg"
                    className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
                  >
                    <Avatar className="size-8 rounded-md">
                      <AvatarFallback className="rounded-md bg-sidebar-accent text-xs">
                        {iniciales(user?.name)}
                      </AvatarFallback>
                    </Avatar>
                    <div className="grid flex-1 text-left text-sm leading-tight">
                      <span className="truncate font-medium">{user?.name ?? "…"}</span>
                      <span className="truncate text-xs text-sidebar-foreground/70">
                        {user?.email}
                      </span>
                    </div>
                    <ChevronsUpDown className="ml-auto size-4" />
                  </SidebarMenuButton>
                </DropdownMenuTrigger>
                <DropdownMenuContent side="top" align="start" className="w-56">
                  <DropdownMenuLabel className="font-normal">
                    <div className="text-sm font-medium">{user?.name}</div>
                    <div className="text-xs text-muted-foreground">{user?.email}</div>
                  </DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem onClick={salir}>
                    <LogOut />
                    Cerrar sesión
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            ) : (
              <SidebarMenuButton asChild tooltip="Entrar">
                <Link href="/login">
                  <LogIn />
                  <span>Entrar</span>
                </Link>
              </SidebarMenuButton>
            )}
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
