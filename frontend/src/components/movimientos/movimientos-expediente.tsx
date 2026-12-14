"use client"

import { useEffect, useMemo, useState } from "react"
import Link from "next/link"
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import {
  Download,
  Eye,
  FilePlus,
  Paperclip,
  Pencil,
  PenLine,
  Plus,
  Send,
  Trash2,
} from "lucide-react"
import { toast } from "sonner"
import { escritosApi } from "@/lib/escritos"
import { movimientosApi, rutaRedactar, type Movimiento } from "@/lib/movimientos"
import { rutaEnvioSimple } from "@/lib/envios-puma"
import { formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { ColumnaOrdenable, DataTable, Paginacion, paginasDe } from "@/components/data-table"
import { MovimientoDialog } from "@/components/movimientos/movimiento-dialog"
import { AdjuntosMovimientoDialog } from "@/components/movimientos/adjuntos-movimiento-dialog"
import { CatalogosMovimiento } from "@/components/movimientos/catalogos-movimiento"

const PAGE_SIZE = 10

/** Movimientos registrados en el sistema para un expediente (no los de PUMA). */
export function MovimientosExpediente({ expedienteId }: { expedienteId: number }) {
  const [nuevo, setNuevo] = useState(false)
  const [paraEscrito, setParaEscrito] = useState<Movimiento | null>(null)
  const [editando, setEditando] = useState<Movimiento | null>(null)
  const [conAdjuntos, setConAdjuntos] = useState<Movimiento | null>(null)
  const [page, setPage] = useState(0)
  const qc = useQueryClient()

  const borrar = useMutation({
    mutationFn: (m: Movimiento) => movimientosApi.borrar(m.id),
    onSuccess: async (_, m) => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["movimientos", expedienteId] }),
        qc.invalidateQueries({ queryKey: ["movimientos", "todos"] }),
        m.id_escrito && qc.invalidateQueries({ queryKey: ["escrito", m.id_escrito] }),
      ])
      toast.success("Movimiento borrado")
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "No se pudo borrar"),
  })

  // Paginado en el servidor: el orden de las columnas aplica a la página actual.
  const { data, isLoading, isPlaceholderData } = useQuery({
    queryKey: ["movimientos", expedienteId, page],
    queryFn: () =>
      movimientosApi.listar(expedienteId, { limit: PAGE_SIZE, offset: page * PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })
  const { paginas, hayMas } = paginasDe(page, data?.total, PAGE_SIZE)

  // Al borrar el último movimiento de la última página, volver a la anterior.
  useEffect(() => {
    if (data && !isPlaceholderData && page > 0 && page >= paginas) setPage(Math.max(paginas - 1, 0))
  }, [data, isPlaceholderData, page, paginas])

  const columnas = useMemo<ColumnDef<Movimiento>[]>(() => {
    const volver = `/expedientes/${expedienteId}`
    return [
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
        id: "estado",
        accessorFn: (m) => m.estado.nombre,
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Estado" />,
        cell: ({ row }) => <Badge variant="info">{row.original.estado.nombre}</Badge>,
      },
      {
        id: "secretaria",
        accessorFn: (m) => m.secretaria ?? "",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Secretaría" />,
        cell: ({ row }) =>
          row.original.secretaria ?? <span className="text-muted-foreground">—</span>,
      },
      {
        accessorKey: "descripcion",
        header: "Descripción",
        cell: ({ row }) => (
          <div className="max-w-xl">
            <p className="whitespace-pre-line">{row.original.descripcion}</p>
            <CatalogosMovimiento movimiento={row.original} />
          </div>
        ),
      },
      {
        id: "tipo_escrito",
        accessorFn: (m) => m.tipo_escrito ?? "",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Tipo" />,
        cell: ({ row }) =>
          row.original.tipo_escrito ? (
            <span className="capitalize">{row.original.tipo_escrito}</span>
          ) : (
            <span className="text-muted-foreground">—</span>
          ),
      },
      {
        accessorKey: "asunto",
        header: "Asunto",
        cell: ({ row }) => row.original.asunto ?? <span className="text-muted-foreground">—</span>,
      },
      {
        id: "destinatario",
        accessorFn: (m) => m.destinatario?.name ?? "",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Destinatario" />,
        cell: ({ row }) =>
          row.original.destinatario?.name ?? <span className="text-muted-foreground">—</span>,
      },
      {
        id: "escrito",
        header: "Escrito",
        cell: ({ row }) => {
          const e = row.original.escrito
          if (!e) return <span className="text-muted-foreground">—</span>
          return (
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs">{e.referencia}</span>
                <Badge variant={e.estado === "finalizado" ? "exito" : "advertencia"}>
                  {e.estado === "finalizado" ? "Finalizado" : "Borrador"}
                </Badge>
              </div>
              <p className="text-xs text-muted-foreground">
                {e.propio ? e.asunto : "De otro usuario"}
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
              <Button variant="ghost" size="sm" onClick={() => setEditando(m)}>
                <Pencil />
                Editar
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setConAdjuntos(m)}>
                <Paperclip />
                Adjuntos
              </Button>
              <Button asChild variant="ghost" size="sm">
                <Link href={rutaEnvioSimple(expedienteId, m.id)}>
                  <Send />
                  Enviar a PUMA
                </Link>
              </Button>
              {!e && (
                <Button variant="ghost" size="sm" onClick={() => setParaEscrito(m)}>
                  <FilePlus />
                  Agregar escrito
                </Button>
              )}
              {e?.propio && e.estado === "borrador" && (
                <Button asChild variant="ghost" size="sm">
                  <Link href={rutaRedactar(e.id, volver)}>
                    <PenLine />
                    Editar escrito
                  </Link>
                </Button>
              )}
              {e?.propio && e.estado === "finalizado" && (
                <>
                  <Button asChild variant="ghost" size="sm">
                    <Link href={`/escritos/${e.id}`}>
                      <Eye />
                      Ver
                    </Link>
                  </Button>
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
                    .docx
                  </Button>
                </>
              )}
              <Button
                variant="ghost"
                size="sm"
                className="text-destructive hover:text-destructive"
                disabled={borrar.isPending && borrar.variables?.id === m.id}
                onClick={() => {
                  const aviso = e ? " El escrito vinculado no se borra." : ""
                  if (confirm(`¿Borrar el movimiento «${m.descripcion.slice(0, 60)}»?${aviso}`))
                    borrar.mutate(m)
                }}
              >
                <Trash2 />
                Borrar
              </Button>
            </div>
          )
        },
      },
    ]
  }, [expedienteId, borrar])

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Movimientos</h2>
          <p className="text-sm text-muted-foreground">
            Movimientos registrados en el sistema y sus escritos.
          </p>
        </div>
        <Button onClick={() => setNuevo(true)}>
          <Plus />
          Nuevo movimiento
        </Button>
      </div>

      <DataTable
        columns={columnas}
        data={data?.items}
        cargando={isLoading}
        actualizando={isPlaceholderData}
        vacio="Todavía no hay movimientos registrados."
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

      <MovimientoDialog expedienteId={expedienteId} abierto={nuevo} onAbiertoChange={setNuevo} />
      <MovimientoDialog
        expedienteId={expedienteId}
        abierto={!!paraEscrito}
        onAbiertoChange={(v) => !v && setParaEscrito(null)}
        modo="escrito"
        movimiento={paraEscrito}
      />
      <MovimientoDialog
        expedienteId={expedienteId}
        abierto={!!editando}
        onAbiertoChange={(v) => !v && setEditando(null)}
        modo="editar"
        movimiento={editando}
      />
      <AdjuntosMovimientoDialog movimiento={conAdjuntos} onCerrar={() => setConAdjuntos(null)} />
    </section>
  )
}
