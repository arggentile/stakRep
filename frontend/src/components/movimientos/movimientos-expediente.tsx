"use client"

import { useMemo, useState } from "react"
import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Download, Eye, FilePlus, PenLine, Plus } from "lucide-react"
import { toast } from "sonner"
import { escritosApi } from "@/lib/escritos"
import { movimientosApi, rutaRedactar, type Movimiento } from "@/lib/movimientos"
import { formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { ColumnaOrdenable, DataTable } from "@/components/data-table"
import { MovimientoDialog } from "@/components/movimientos/movimiento-dialog"

/** Movimientos registrados en el sistema para un expediente (no los de PUMA). */
export function MovimientosExpediente({ expedienteId }: { expedienteId: number }) {
  const [nuevo, setNuevo] = useState(false)
  const [paraEscrito, setParaEscrito] = useState<Movimiento | null>(null)

  const { data: movimientos, isLoading } = useQuery<Movimiento[]>({
    queryKey: ["movimientos", expedienteId],
    queryFn: () => movimientosApi.listar(expedienteId),
  })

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
        accessorKey: "descripcion",
        header: "Descripción",
        cell: ({ row }) => (
          <p className="max-w-xl whitespace-pre-line">{row.original.descripcion}</p>
        ),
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
            </div>
          )
        },
      },
    ]
  }, [expedienteId])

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
        data={movimientos}
        cargando={isLoading}
        porPagina={10}
        vacio="Todavía no hay movimientos registrados."
      />

      <MovimientoDialog expedienteId={expedienteId} abierto={nuevo} onAbiertoChange={setNuevo} />
      <MovimientoDialog
        expedienteId={expedienteId}
        abierto={!!paraEscrito}
        onAbiertoChange={(v) => !v && setParaEscrito(null)}
        movimiento={paraEscrito}
      />
    </section>
  )
}
