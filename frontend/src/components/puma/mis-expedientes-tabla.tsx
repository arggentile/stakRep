"use client"

import { useMemo, useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { FolderOpen, FolderPlus, Loader2 } from "lucide-react"
import { toast } from "sonner"
import { ApiError } from "@/lib/api"
import { expedientesApi, UUID_V4, type Expediente } from "@/lib/expedientes"
import { formatDate } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { ColumnaOrdenable, DataTable } from "@/components/data-table"
import { DatosView, extraerLista } from "@/components/datos-view"

/** Un ítem de `mis-expedientes` de PUMA (campos observados; el resto, si hay expand, va aparte). */
export interface ExpedientePuma {
  id_expediente: string
  numero_expediente?: string
  caratula?: string
  estado_expediente?: string
  tipo_proceso?: string
  tipos_de_acciones?: string
  fuero?: string
  organismo_radicacion_actual?: string
  fecha_ultimo_proveido?: string
  [otro: string]: unknown
}

export interface PaginadoPuma {
  totalCount: number
  pageCount: number
  currentPage: number
  perPage: number
}

const CAMPOS_CONOCIDOS = new Set([
  "id_expediente",
  "numero_expediente",
  "caratula",
  "estado_expediente",
  "tipo_proceso",
  "tipos_de_acciones",
  "fuero",
  "organismo_radicacion_actual",
  "fecha_ultimo_proveido",
])

/**
 * Saca de la respuesta de PUMA (`data`) los ítems y la paginación:
 * `{items: [...], paginado: {...}, links: {...}}`. Si no tiene esa forma, prueba con
 * `extraerLista`. Devuelve null si no hay una lista de expedientes con `id_expediente` UUID v4.
 */
export function extraerPaginaPuma(
  datos: unknown,
): { items: ExpedientePuma[]; paginado: PaginadoPuma | null } | null {
  const sobre = typeof datos === "object" && datos !== null ? (datos as Record<string, unknown>) : null
  const items = Array.isArray(sobre?.items) ? sobre.items : extraerLista(datos)
  if (!items) return null
  const validos = items.every(
    (i) =>
      typeof i === "object" &&
      i !== null &&
      typeof (i as Record<string, unknown>).id_expediente === "string" &&
      UUID_V4.test((i as Record<string, string>).id_expediente),
  )
  if (!validos) return null
  const p = sobre?.paginado as Partial<PaginadoPuma> | undefined
  const paginado =
    p && typeof p.currentPage === "number" && typeof p.pageCount === "number"
      ? (p as PaginadoPuma)
      : null
  return { items: items as ExpedientePuma[], paginado }
}

/**
 * Tabla de "Mis expedientes en PUMA" con la acción de crear el expediente local vinculado
 * (o abrirlo, si ya existe). Los vínculos se consultan en una sola llamada por página.
 */
export function MisExpedientesTabla({
  items,
  actualizando,
}: {
  items: ExpedientePuma[]
  actualizando: boolean
}) {
  const ids = useMemo(() => items.map((i) => i.id_expediente.toLowerCase()), [items])

  const vinculos = useQuery<Expediente[]>({
    queryKey: ["expedientes", "vinculados", ids],
    queryFn: () => expedientesApi.vinculados(ids),
    enabled: ids.length > 0,
  })
  const locales = useMemo(
    () => new Map((vinculos.data ?? []).map((e) => [e.id_expediente_puma.toLowerCase(), e])),
    [vinculos.data],
  )

  const columnas = useMemo<ColumnDef<ExpedientePuma>[]>(
    () => [
      {
        accessorKey: "numero_expediente",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Número" />,
        cell: ({ row }) => (
          <span className="whitespace-nowrap font-mono text-xs font-medium">
            {row.original.numero_expediente ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "caratula",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Carátula" />,
        cell: ({ row }) => (
          <div className="min-w-64 max-w-xl">
            <p className="font-medium">{row.original.caratula ?? "—"}</p>
            {row.original.tipo_proceso && (
              <p className="text-xs text-muted-foreground">{row.original.tipo_proceso}</p>
            )}
          </div>
        ),
      },
      {
        accessorKey: "estado_expediente",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Estado" />,
        cell: ({ row }) =>
          row.original.estado_expediente ? (
            <Badge variant="neutro">{row.original.estado_expediente}</Badge>
          ) : (
            "—"
          ),
      },
      {
        id: "radicacion",
        accessorFn: (i) => i.organismo_radicacion_actual ?? "",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Radicación" />,
        cell: ({ row }) => (
          <div className="max-w-xs text-sm">
            <p>{row.original.organismo_radicacion_actual ?? "—"}</p>
            {row.original.fuero && (
              <p className="text-xs text-muted-foreground">Fuero {row.original.fuero}</p>
            )}
          </div>
        ),
      },
      {
        accessorKey: "fecha_ultimo_proveido",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Último proveído" />,
        cell: ({ row }) => {
          const f = row.original.fecha_ultimo_proveido
          return (
            <span className="whitespace-nowrap text-muted-foreground">
              {f && !Number.isNaN(Date.parse(f)) ? formatDate(f) : (f ?? "—")}
            </span>
          )
        },
      },
      {
        id: "local",
        header: () => <span className="sr-only">Expediente local</span>,
        cell: ({ row }) => (
          <AccionLocal
            item={row.original}
            local={locales.get(row.original.id_expediente.toLowerCase())}
            cargando={vinculos.isLoading}
          />
        ),
      },
    ],
    [locales, vinculos.isLoading],
  )

  const ampliados = items.filter((i) => Object.keys(i).some((k) => !CAMPOS_CONOCIDOS.has(k)))

  return (
    <div className="space-y-4">
      <DataTable columns={columnas} data={items} actualizando={actualizando} />
      {ampliados.length > 0 && (
        <details className="rounded-lg border bg-card p-4">
          <summary className="cursor-pointer text-sm font-medium">
            Datos ampliados (expand) de {ampliados.length} expedientes
          </summary>
          <div className="mt-4">
            <DatosView valor={items} />
          </div>
        </details>
      )}
    </div>
  )
}

function AccionLocal({
  item,
  local,
  cargando,
}: {
  item: ExpedientePuma
  local: Expediente | undefined
  cargando: boolean
}) {
  const qc = useQueryClient()
  const router = useRouter()
  const [creado, setCreado] = useState<Expediente | null>(null)

  const crear = useMutation({
    mutationFn: () =>
      expedientesApi.crear({
        id_expediente_puma: item.id_expediente,
        caratula: item.caratula,
        numero_expediente: item.numero_expediente,
        estado_expediente: item.estado_expediente,
        tipo_proceso: item.tipo_proceso,
      }),
    onSuccess: (exp) => {
      setCreado(exp)
      toast.success(`Expediente local #${exp.id} creado`, {
        description: item.caratula ?? item.numero_expediente,
        action: { label: "Abrir", onClick: () => router.push(`/expedientes/${exp.id}`) },
      })
    },
    onError: (e) => {
      // 409: otro usuario (u otra pestaña) lo vinculó mientras tanto. Se refresca el vínculo.
      if (e instanceof ApiError && e.status === 409) toast.info("Ese expediente ya tenía expediente local.")
      else toast.error(e instanceof Error ? e.message : "No se pudo crear el expediente")
    },
    // Invalida el listado de expedientes, la búsqueda rápida y los vínculos de esta página.
    onSettled: () => qc.invalidateQueries({ queryKey: ["expedientes"] }),
  })

  const existente = local ?? creado
  if (existente)
    return (
      <div className="flex justify-end">
        <Button asChild variant="outline" size="sm">
          <Link href={`/expedientes/${existente.id}`}>
            <FolderOpen />
            Abrir #{existente.id}
          </Link>
        </Button>
      </div>
    )

  if (cargando)
    return (
      <div className="flex justify-end">
        <Skeleton className="h-8 w-40" />
      </div>
    )

  return (
    <div className="flex justify-end">
      <Button size="sm" onClick={() => crear.mutate()} disabled={crear.isPending}>
        {crear.isPending ? <Loader2 className="animate-spin" /> : <FolderPlus />}
        {crear.isPending ? "Creando…" : "Crear expediente local"}
      </Button>
    </div>
  )
}
