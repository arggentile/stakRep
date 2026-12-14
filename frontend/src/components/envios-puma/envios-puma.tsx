"use client"

import { useMemo, useState } from "react"
import Link from "next/link"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Eye, Send } from "lucide-react"
import {
  enviosPumaApi,
  OPERACIONES,
  rutaEnvioSimple,
  type EnvioPuma,
  type EstadoEnvio,
} from "@/lib/envios-puma"
import { formatBytes, formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { DataTable, Paginacion, paginasDe } from "@/components/data-table"
import { DatosView } from "@/components/datos-view"

const PAGE_SIZE = 10

const ESTADOS: Record<EstadoEnvio, { texto: string; variante: "exito" | "advertencia" | "destructive" }> =
  {
    enviado: { texto: "Enviado", variante: "exito" },
    pendiente: { texto: "Pendiente", variante: "advertencia" },
    error: { texto: "Error", variante: "destructive" },
  }

export function EstadoEnvioBadge({ estado }: { estado: EstadoEnvio }) {
  const e = ESTADOS[estado] ?? { texto: estado, variante: "advertencia" as const }
  return <Badge variant={e.variante}>{e.texto}</Badge>
}

/** Descripción del movimiento enviado (`ExpedienteMovimiento.descripcion` del body). */
function descripcionEnviada(envio: EnvioPuma): string | null {
  const mov = envio.datos?.ExpedienteMovimiento
  if (mov && typeof mov === "object" && "descripcion" in mov) {
    const d = (mov as { descripcion?: unknown }).descripcion
    return typeof d === "string" && d ? d : null
  }
  return null
}

/** Historial de envíos a PUMA de un expediente (tabla única `envio_puma`). */
export function EnviosPumaExpediente({ expedienteId }: { expedienteId: number }) {
  const [page, setPage] = useState(0)
  const [viendo, setViendo] = useState<EnvioPuma | null>(null)

  const { data, isLoading, isPlaceholderData } = useQuery({
    queryKey: ["envios-puma", expedienteId, page],
    queryFn: () =>
      enviosPumaApi.listar({ idExpediente: expedienteId, limit: PAGE_SIZE, offset: page * PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })
  const { paginas, hayMas } = paginasDe(page, data?.total, PAGE_SIZE)

  const columnas = useMemo<ColumnDef<EnvioPuma>[]>(
    () => [
      {
        accessorKey: "created_at",
        header: "Fecha",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-muted-foreground">
            {formatDateTime(row.original.created_at)}
          </span>
        ),
      },
      {
        accessorKey: "operacion",
        header: "Operación",
        cell: ({ row }) => OPERACIONES[row.original.operacion] ?? row.original.operacion,
      },
      {
        accessorKey: "estado",
        header: "Estado",
        cell: ({ row }) => <EstadoEnvioBadge estado={row.original.estado} />,
      },
      {
        id: "descripcion",
        header: "Descripción",
        cell: ({ row }) => (
          <p className="max-w-md whitespace-pre-line">
            {descripcionEnviada(row.original) ?? <span className="text-muted-foreground">—</span>}
          </p>
        ),
      },
      {
        accessorKey: "mensaje",
        header: "Mensaje de PUMA",
        cell: ({ row }) =>
          row.original.mensaje ? (
            <p
              className={
                row.original.estado === "error" ? "max-w-sm text-destructive" : "max-w-sm"
              }
            >
              {row.original.mensaje}
            </p>
          ) : (
            <span className="text-muted-foreground">—</span>
          ),
      },
      {
        id: "acciones",
        header: () => <span className="sr-only">Acciones</span>,
        cell: ({ row }) => (
          <div className="flex justify-end">
            <Button variant="ghost" size="sm" onClick={() => setViendo(row.original)}>
              <Eye />
              Ver
            </Button>
          </div>
        ),
      },
    ],
    [],
  )

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Envíos a PUMA</h2>
          <p className="text-sm text-muted-foreground">
            Todo lo que se mandó a PUMA desde este expediente, también los envíos rechazados.
          </p>
        </div>
        <Button asChild variant="outline">
          <Link href={rutaEnvioSimple(expedienteId)}>
            <Send />
            Envío simple
          </Link>
        </Button>
      </div>

      <DataTable
        columns={columnas}
        data={data?.items}
        cargando={isLoading}
        actualizando={isPlaceholderData}
        vacio="Todavía no se envió nada a PUMA."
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

      <EnvioPumaDialog envio={viendo} onCerrar={() => setViendo(null)} />
    </section>
  )
}

/** Detalle de un envío: lo que se mandó (sin el contenido de los archivos) y lo que respondió. */
export function EnvioPumaDialog({
  envio,
  onCerrar,
}: {
  envio: EnvioPuma | null
  onCerrar: () => void
}) {
  return (
    <Dialog open={!!envio} onOpenChange={(v) => !v && onCerrar()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>
            {envio ? (OPERACIONES[envio.operacion] ?? envio.operacion) : "Envío"} a PUMA
          </DialogTitle>
          <DialogDescription className="font-mono text-xs">{envio?.id}</DialogDescription>
        </DialogHeader>
        {envio && (
          <div className="space-y-5 text-sm">
            <dl className="grid gap-3 sm:grid-cols-4">
              <Item titulo="Estado">
                <EstadoEnvioBadge estado={envio.estado} />
              </Item>
              <Item titulo="Respuesta HTTP">{envio.status_code ?? "Sin respuesta"}</Item>
              <Item titulo="Enviado">{formatDateTime(envio.created_at)}</Item>
              <Item titulo="Id en PUMA">
                {envio.id_puma ? <span className="font-mono">{envio.id_puma}</span> : "—"}
              </Item>
            </dl>
            {envio.mensaje && (
              <div
                className={
                  envio.estado === "error"
                    ? "rounded-md border border-destructive/30 bg-destructive/5 p-3 text-destructive"
                    : "rounded-md border bg-muted/40 p-3"
                }
              >
                {envio.mensaje}
              </div>
            )}
            {envio.url && (
              <p className="break-all font-mono text-xs text-muted-foreground">{envio.url}</p>
            )}

            {!!envio.archivos?.length && (
              <section>
                <h3 className="mb-2 font-semibold">Archivos</h3>
                <ul className="divide-y rounded-md border">
                  {envio.archivos.map((a, i) => (
                    <li key={i} className="flex flex-wrap items-center justify-between gap-2 p-2">
                      <span>
                        <Badge variant={a.campo === "Archivo" ? "info" : "neutro"} className="mr-2">
                          {a.campo === "Archivo" ? "Firmado" : "Adjunto"}
                        </Badge>
                        {a.nombre}
                      </span>
                      <span className="font-mono text-xs text-muted-foreground" title={a.sha256}>
                        {formatBytes(a.tamanio)} · sha256 {a.sha256.slice(0, 12)}…
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <section>
              <h3 className="mb-2 font-semibold">Datos enviados</h3>
              <DatosView valor={envio.datos} />
            </section>
            {envio.respuesta != null && (
              <section>
                <h3 className="mb-2 font-semibold">Respuesta de PUMA</h3>
                <DatosView valor={envio.respuesta} />
              </section>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

function Item({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{titulo}</dt>
      <dd className="mt-1">{children}</dd>
    </div>
  )
}
