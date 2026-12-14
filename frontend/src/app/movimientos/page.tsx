"use client"

import Link from "next/link"
import { useState } from "react"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Eye, FolderOpen, PenLine } from "lucide-react"
import { movimientosApi, rutaRedactar, type Movimiento } from "@/lib/movimientos"
import { useRequireAuth } from "@/lib/use-require-auth"
import { formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Label, Select } from "@/components/ui/input"
import { ColumnaOrdenable, DataTable, Paginacion } from "@/components/data-table"
import { CatalogosMovimiento } from "@/components/movimientos/catalogos-movimiento"

const PAGE_SIZE = 20

const sinDato = <span className="text-muted-foreground">—</span>

// El orden de las columnas aplica a la página actual (la API devuelve por fecha descendente).
const columnas: ColumnDef<Movimiento>[] = [
  {
    accessorKey: "fecha_creacion",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Fecha" />,
    cell: ({ row }) => (
      <span className="whitespace-nowrap text-muted-foreground">
        {formatDateTime(row.original.fecha_creacion)}
      </span>
    ),
  },
  {
    id: "expediente",
    accessorFn: (m) => m.expediente.numero_expediente ?? "",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Expediente" />,
    cell: ({ row }) => {
      const { id, numero_expediente, caratula } = row.original.expediente
      return (
        <div className="max-w-xs">
          <Link href={`/expedientes/${id}`} className="font-medium text-primary hover:underline">
            {numero_expediente ?? `#${id}`}
          </Link>
          {caratula && (
            <p className="line-clamp-2 text-xs text-muted-foreground" title={caratula}>
              {caratula}
            </p>
          )}
        </div>
      )
    },
  },
  {
    id: "estado",
    accessorFn: (m) => m.estado.nombre,
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Estado" />,
    cell: ({ row }) => <Badge variant="info">{row.original.estado.nombre}</Badge>,
  },
  {
    id: "secretaria",
    accessorFn: (m) => m.secretaria ?? "",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Secretaría" />,
    cell: ({ row }) => row.original.secretaria ?? sinDato,
  },
  {
    accessorKey: "descripcion",
    header: "Descripción",
    cell: ({ row }) => (
      <div className="max-w-md">
        <p className="whitespace-pre-line">{row.original.descripcion}</p>
        <CatalogosMovimiento movimiento={row.original} />
      </div>
    ),
  },
  {
    id: "destinatario",
    accessorFn: (m) => m.destinatario?.name ?? "",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Destinatario" />,
    cell: ({ row }) => row.original.destinatario?.name ?? sinDato,
  },
  {
    id: "escrito",
    header: "Escrito",
    cell: ({ row }) => {
      const e = row.original.escrito
      if (!e) return sinDato
      return (
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs">{e.referencia}</span>
            <Badge variant={e.estado === "finalizado" ? "exito" : "advertencia"}>
              {e.estado === "finalizado" ? "Finalizado" : "Borrador"}
            </Badge>
          </div>
          <p className="text-xs text-muted-foreground">
            {e.propio ? (row.original.asunto ?? e.asunto) : "De otro usuario"}
          </p>
        </div>
      )
    },
  },
  {
    id: "acciones",
    header: () => <span className="sr-only">Acciones</span>,
    cell: ({ row }) => {
      const m = row.original
      const e = m.escrito
      return (
        <div className="flex justify-end gap-1">
          <Button asChild variant="ghost" size="sm">
            <Link href={`/expedientes/${m.id_expediente}`}>
              <FolderOpen />
              Expediente
            </Link>
          </Button>
          {e?.propio && e.estado === "borrador" && (
            <Button asChild variant="ghost" size="sm">
              <Link href={rutaRedactar(e.id, "/movimientos")}>
                <PenLine />
                Editar escrito
              </Link>
            </Button>
          )}
          {e?.propio && e.estado === "finalizado" && (
            <Button asChild variant="ghost" size="sm">
              <Link href={`/escritos/${e.id}`}>
                <Eye />
                Ver escrito
              </Link>
            </Button>
          )}
        </div>
      )
    },
  },
]

export default function MovimientosPage() {
  const token = useRequireAuth()
  const [page, setPage] = useState(0)
  const [idEstado, setIdEstado] = useState("")

  const { data: estados } = useQuery({
    queryKey: ["estados-movimiento"],
    queryFn: movimientosApi.estados,
    enabled: !!token,
  })

  const {
    data: movimientos,
    isLoading,
    isPlaceholderData,
  } = useQuery<Movimiento[]>({
    queryKey: ["movimientos", "todos", page, idEstado],
    queryFn: () =>
      movimientosApi.listarTodos({
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        idEstado: idEstado || undefined,
      }),
    enabled: !!token,
    placeholderData: keepPreviousData,
  })

  const hayMas = (movimientos?.length ?? 0) === PAGE_SIZE

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-bold tracking-tight">Movimientos</h1>
        <p className="mt-1 text-muted-foreground">
          Movimientos registrados en todos los expedientes, del más reciente al más viejo. Para
          crear o editar uno, entrá al expediente.
        </p>
      </header>

      <div className="flex max-w-xs flex-col gap-1.5">
        <Label htmlFor="filtro-estado">Estado</Label>
        <Select
          id="filtro-estado"
          value={idEstado}
          onChange={(e) => {
            setIdEstado(e.target.value)
            setPage(0)
          }}
        >
          <option value="">Todos</option>
          {estados?.map((e) => (
            <option key={e.id} value={e.id}>
              {e.nombre}
            </option>
          ))}
        </Select>
      </div>

      {!isLoading && token && movimientos?.length === 0 && page === 0 ? (
        <div className="rounded-lg border border-dashed p-10 text-center text-muted-foreground">
          {idEstado ? "No hay movimientos con ese estado." : "Todavía no hay movimientos."}
        </div>
      ) : (
        <>
          <DataTable
            columns={columnas}
            data={movimientos}
            cargando={isLoading || !token}
            actualizando={isPlaceholderData}
            vacio="No hay más movimientos."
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
