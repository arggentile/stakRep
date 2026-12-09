"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { Fragment } from "react"
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"

const NOMBRES: Record<string, string> = {
  expedientes: "Expedientes",
  escritos: "Escritos",
  puma: "PUMA",
  "mis-expedientes": "Mis expedientes",
  movimientos: "Movimientos",
  archivos: "Archivos",
  posts: "Posts",
  nuevo: "Nuevo",
  new: "Nuevo",
  editar: "Editar",
  redactar: "Redactar",
  login: "Entrar",
  register: "Crear cuenta",
  admin: "Administración",
  audit: "Auditoría",
  tematicas: "Temáticas",
  "criterios-actuacion": "Criterios de actuación",
}

/**
 * Rutas que existen como página. Los segmentos intermedios que no son página
 * (p. ej. `/puma/movimientos`) se muestran sin link. `:id` = cualquier segmento dinámico.
 */
const RUTAS = [
  "/",
  "/expedientes",
  "/expedientes/nuevo",
  "/expedientes/:id",
  "/expedientes/:id/editar",
  "/expedientes/:id/puma",
  "/expedientes/:id/puma/movimientos",
  "/escritos",
  "/escritos/nuevo",
  "/escritos/:id",
  "/escritos/:id/redactar",
  "/puma/mis-expedientes",
  "/posts/new",
  "/posts/:id",
  "/admin/audit",
  "/admin/tematicas",
  "/admin/criterios-actuacion",
  "/admin/audit/:id",
]

function esPagina(segmentos: string[]): boolean {
  return RUTAS.some((ruta) => {
    const partes = ruta.split("/").filter(Boolean)
    return (
      partes.length === segmentos.length &&
      partes.every((p, i) => p === ":id" || p === segmentos[i])
    )
  })
}

function etiqueta(segmento: string): string {
  const s = decodeURIComponent(segmento)
  if (NOMBRES[s]) return NOMBRES[s]
  // UUID u otro identificador largo: se abrevia
  if (s.length > 12) return `#${s.slice(0, 8)}…`
  return `#${s}`
}

export function AppBreadcrumbs() {
  const pathname = usePathname()
  const segmentos = pathname.split("/").filter(Boolean)

  // El blog vive en "/" (Posts): lo agregamos como raíz de sus rutas.
  const enBlog = segmentos.length === 0 || segmentos[0] === "posts"
  const migas = segmentos.map((seg, i) => {
    const hasta = segmentos.slice(0, i + 1)
    return { texto: etiqueta(seg), href: "/" + hasta.join("/"), link: esPagina(hasta) }
  })
  if (enBlog) {
    migas.splice(0, segmentos[0] === "posts" ? 1 : 0, { texto: "Posts", href: "/", link: true })
  }

  return (
    <Breadcrumb>
      <BreadcrumbList>
        {migas.map((miga, i) => {
          const ultima = i === migas.length - 1
          return (
            <Fragment key={miga.href + i}>
              {i > 0 && <BreadcrumbSeparator />}
              <BreadcrumbItem>
                {ultima ? (
                  <BreadcrumbPage>{miga.texto}</BreadcrumbPage>
                ) : miga.link ? (
                  <BreadcrumbLink asChild>
                    <Link href={miga.href}>{miga.texto}</Link>
                  </BreadcrumbLink>
                ) : (
                  <span>{miga.texto}</span>
                )}
              </BreadcrumbItem>
            </Fragment>
          )
        })}
      </BreadcrumbList>
    </Breadcrumb>
  )
}
