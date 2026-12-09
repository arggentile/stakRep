"use client"

import Link from "next/link"
import { useState } from "react"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Pencil, Plus } from "lucide-react"
import { expedientesApi, UUID_V4, type Expediente } from "@/lib/expedientes"
import { useRequireAuth } from "@/lib/use-require-auth"
import { formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { FieldError, Input } from "@/components/ui/input"
import { ColumnaOrdenable, DataTable, Paginacion } from "@/components/data-table"

const PAGE_SIZE = 20

// El orden de las columnas aplica a la página actual (la API pagina sin ordenar a pedido).
const columnas: ColumnDef<Expediente>[] = [
  {
    accessorKey: "id",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="#" />,
    cell: ({ row }) => <span className="text-muted-foreground">{row.original.id}</span>,
  },
  {
    accessorKey: "numero_expediente",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Número" />,
    cell: ({ row }) => (
      <span className="whitespace-nowrap font-mono text-xs">
        {row.original.numero_expediente ?? "—"}
      </span>
    ),
  },
  {
    accessorKey: "caratula",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Carátula" />,
    cell: ({ row }) => {
      const { id, caratula, id_expediente_puma, tipo_proceso } = row.original
      return (
        <div>
          <Link href={`/expedientes/${id}`} className="font-medium text-primary hover:underline">
            {caratula ?? (
              // Sin carátula todavía: se guarda la primera vez que se abre el expediente.
              <span className="font-mono text-xs" title="Carátula pendiente: abrí el expediente">
                {id_expediente_puma}
              </span>
            )}
          </Link>
          {tipo_proceso && <p className="text-xs text-muted-foreground">{tipo_proceso}</p>}
        </div>
      )
    },
  },
  {
    accessorKey: "estado_expediente",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Estado" />,
    cell: ({ row }) =>
      row.original.estado_expediente ? (
        <Badge variant="neutro">{row.original.estado_expediente}</Badge>
      ) : (
        <span className="text-muted-foreground">—</span>
      ),
  },
  {
    accessorKey: "fecha_creacion",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Creado" />,
    cell: ({ row }) => (
      <span className="text-muted-foreground">{formatDateTime(row.original.fecha_creacion)}</span>
    ),
  },
  {
    accessorKey: "updated_at",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Modificado" />,
    cell: ({ row }) => (
      <span className="text-muted-foreground">{formatDateTime(row.original.updated_at)}</span>
    ),
  },
  {
    id: "acciones",
    header: () => <span className="sr-only">Acciones</span>,
    cell: ({ row }) => (
      <div className="text-right">
        <Button asChild variant="ghost" size="sm">
          <Link href={`/expedientes/${row.original.id}/editar`}>
            <Pencil />
            Editar
          </Link>
        </Button>
      </div>
    ),
  },
]

export default function ExpedientesPage() {
  const token = useRequireAuth()
  const [page, setPage] = useState(0)
  const [busqueda, setBusqueda] = useState("")
  const [filtro, setFiltro] = useState<string | null>(null)
  const [errorBusqueda, setErrorBusqueda] = useState<string | null>(null)

  const {
    data: expedientes,
    isLoading,
    isPlaceholderData,
  } = useQuery<Expediente[]>({
    queryKey: ["expedientes", page, filtro],
    queryFn: () =>
      expedientesApi.listar({
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        puma: filtro ?? undefined,
      }),
    enabled: !!token,
    // Al paginar se mantiene la página anterior en pantalla (con el velo "Cargando…").
    placeholderData: keepPreviousData,
  })

  const buscar = (e: React.FormEvent) => {
    e.preventDefault()
    const q = busqueda.trim()
    if (!q) return limpiar()
    if (!UUID_V4.test(q)) {
      setErrorBusqueda("Ingresá un UUID v4 completo")
      return
    }
    setErrorBusqueda(null)
    setPage(0)
    setFiltro(q.toLowerCase())
  }

  const limpiar = () => {
    setBusqueda("")
    setFiltro(null)
    setErrorBusqueda(null)
    setPage(0)
  }

  const hayMas = (expedientes?.length ?? 0) === PAGE_SIZE

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Expedientes</h1>
          <p className="mt-1 text-muted-foreground">Expedientes vinculados con PUMA.</p>
        </div>
        <div className="flex gap-2">
          <Button asChild variant="outline">
            <Link href="/puma/mis-expedientes">Mis expedientes en PUMA</Link>
          </Button>
          <Button asChild>
            <Link href="/expedientes/nuevo">
              <Plus />
              Nuevo expediente
            </Link>
          </Button>
        </div>
      </header>

      <form onSubmit={buscar} className="flex max-w-xl gap-2">
        <div className="flex-1">
          <Input
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar por ID de PUMA…"
            className="font-mono"
            spellCheck={false}
          />
          <FieldError>{errorBusqueda}</FieldError>
        </div>
        <Button type="submit" variant="secondary">
          Buscar
        </Button>
        {filtro && (
          <Button type="button" variant="ghost" onClick={limpiar}>
            Limpiar
          </Button>
        )}
      </form>

      {!isLoading && token && expedientes?.length === 0 && page === 0 ? (
        <div className="rounded-lg border border-dashed p-10 text-center">
          <p className="text-muted-foreground">
            {filtro ? "No hay ningún expediente con ese ID de PUMA." : "Todavía no hay expedientes."}
          </p>
          {!filtro && (
            <Button asChild variant="link">
              <Link href="/expedientes/nuevo">Crear el primero →</Link>
            </Button>
          )}
        </div>
      ) : (
        <>
          <DataTable
            columns={columnas}
            data={expedientes}
            cargando={isLoading || !token}
            actualizando={isPlaceholderData}
            vacio="No hay más expedientes."
          />
          {(page > 0 || hayMas) && (
            <Paginacion
              pagina={page + 1}
              hayAnterior={page > 0}
              hayMas={hayMas}
              cargando={isPlaceholderData}
              onAnterior={() => setPage((p) => p - 1)}
              onSiguiente={() => setPage((p) => p + 1)}
            />
          )}
        </>
      )}
    </div>
  )
}
