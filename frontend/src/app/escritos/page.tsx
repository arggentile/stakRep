"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Download, PenLine, Plus } from "lucide-react"
import { toast } from "sonner"
import { escritosApi, type Escrito } from "@/lib/escritos"
import { useDebounced } from "@/lib/use-debounced"
import { formatDate } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  CampoBusqueda,
  ColumnaOrdenable,
  DataTable,
  Paginacion,
  paginasDe,
} from "@/components/data-table"

const PAGE_SIZE = 15

// El orden de las columnas aplica a la página actual (el servidor ordena por modificación).
const columnas: ColumnDef<Escrito>[] = [
  {
    accessorKey: "referencia",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Referencia" />,
    cell: ({ row }) => (
      <Link
        href={`/escritos/${row.original.id}`}
        className="font-mono text-xs font-medium text-primary hover:underline"
      >
        {row.original.referencia}
      </Link>
    ),
  },
  {
    accessorKey: "asunto",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Asunto" />,
    cell: ({ row }) => <span className="font-medium">{row.original.asunto}</span>,
  },
  {
    accessorKey: "tipo",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Tipo" />,
    cell: ({ row }) => <span className="capitalize text-muted-foreground">{row.original.tipo}</span>,
  },
  {
    accessorKey: "estado",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Estado" />,
    cell: ({ row }) =>
      row.original.estado === "finalizado" ? (
        <Badge variant="exito">Finalizado</Badge>
      ) : (
        <Badge variant="advertencia">Borrador</Badge>
      ),
  },
  {
    accessorKey: "updated_at",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Modificado" />,
    cell: ({ row }) => (
      <span className="text-muted-foreground">{formatDate(row.original.updated_at)}</span>
    ),
  },
  {
    id: "acciones",
    header: () => <span className="sr-only">Acciones</span>,
    cell: ({ row }) => {
      const e = row.original
      return (
        <div className="text-right">
          {e.estado === "finalizado" ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={() =>
                escritosApi
                  .descargar(e.id)
                  .catch((err) => toast.error(`No se pudo descargar: ${err.message}`))
              }
            >
              <Download />
              Descargar .docx
            </Button>
          ) : (
            <Button asChild variant="ghost" size="sm">
              <Link href={`/escritos/${e.id}/redactar`}>
                <PenLine />
                Continuar
              </Link>
            </Button>
          )}
        </div>
      )
    },
  },
]

export default function EscritosPage() {
  const [page, setPage] = useState(0)
  const [busqueda, setBusqueda] = useState("")
  const q = useDebounced(busqueda.trim())

  const { data, isLoading, isPlaceholderData } = useQuery({
    queryKey: ["escritos", "pagina", page, q],
    queryFn: () => escritosApi.listar({ limit: PAGE_SIZE, offset: page * PAGE_SIZE, q }),
    placeholderData: keepPreviousData,
  })
  const { paginas, hayMas } = paginasDe(page, data?.total, PAGE_SIZE)

  // Si la página quedó fuera de rango (se borraron filas), volver a la última que existe.
  useEffect(() => {
    if (data && !isPlaceholderData && page > 0 && page >= paginas) setPage(Math.max(paginas - 1, 0))
  }, [data, isPlaceholderData, page, paginas])

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Mis escritos</h1>
          <p className="mt-1 text-muted-foreground">Documentos .docx editables con ONLYOFFICE.</p>
        </div>
        <Button asChild>
          <Link href="/escritos/nuevo">
            <Plus />
            Redactar escrito
          </Link>
        </Button>
      </header>

      {!isLoading && data?.total === 0 && !q ? (
        <div className="rounded-lg border border-dashed p-10 text-center">
          <p className="text-muted-foreground">Todavía no hay escritos.</p>
          <Button asChild variant="link">
            <Link href="/escritos/nuevo">Redactar el primero →</Link>
          </Button>
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CampoBusqueda
              value={busqueda}
              onChange={(v) => {
                setBusqueda(v)
                setPage(0)
              }}
              placeholder="Buscar por referencia, asunto, tipo o destinatario…"
            />
            {data && <p className="text-sm text-muted-foreground">{data.total} resultados</p>}
          </div>
          <DataTable
            columns={columnas}
            data={data?.items}
            cargando={isLoading}
            actualizando={isPlaceholderData}
            vacio="Ningún escrito coincide con la búsqueda."
          />
          {paginas > 1 && (
            <Paginacion
              pagina={page + 1}
              total={paginas}
              hayAnterior={page > 0}
              hayMas={hayMas}
              cargando={isPlaceholderData}
              onAnterior={() => setPage((p) => p - 1)}
              onSiguiente={() => setPage((p) => p + 1)}
            />
          )}
        </div>
      )}
    </div>
  )
}
