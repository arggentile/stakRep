"use client"

import Link from "next/link"
import { use } from "react"
import { useQuery } from "@tanstack/react-query"
import { escritosApi, type EscritoDetail, type Evento } from "@/lib/escritos"
import { formatDate } from "@/lib/utils"
import { Button } from "@/components/ui/button"

export default function EscritoDetallePage({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  const { id } = use(params)
  const escritoId = Number(id)

  const { data: escrito, isLoading } = useQuery<EscritoDetail>({
    queryKey: ["escrito", escritoId],
    queryFn: () => escritosApi.obtener(escritoId),
  })

  const { data: eventos } = useQuery<Evento[]>({
    queryKey: ["escrito", escritoId, "eventos"],
    queryFn: () => escritosApi.eventos(escritoId),
    enabled: !!escrito,
  })

  if (isLoading) return <p className="text-slate-500">Cargando…</p>
  if (!escrito) return <p className="text-slate-500">No encontrado.</p>

  const inicio = eventos && eventos.length > 0 ? new Date(eventos[0].momento).getTime() : 0

  return (
    <article className="mx-auto max-w-3xl space-y-6">
      <div>
        <Link href="/escritos" className="text-sm text-brand-600 hover:underline">
          ← Mis escritos
        </Link>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-2xl font-bold">
            <span className="font-mono text-base text-slate-500">{escrito.referencia}</span>{" "}
            {escrito.estado === "finalizado" ? (
              <span className="ml-2 rounded bg-green-100 px-2 py-0.5 align-middle text-sm text-green-700">
                Finalizado
              </span>
            ) : (
              <span className="ml-2 rounded bg-slate-100 px-2 py-0.5 align-middle text-sm text-slate-700">
                Borrador
              </span>
            )}
          </h1>
          {escrito.estado === "finalizado" ? (
            <Button
              onClick={() =>
                escritosApi.descargar(escrito.id).catch((e) => alert(`No se pudo descargar: ${e.message}`))
              }
            >
              Descargar .docx
            </Button>
          ) : (
            <Link href={`/escritos/${escrito.id}/redactar`}>
              <Button>Continuar redacción</Button>
            </Link>
          )}
        </div>
      </div>

      {escrito.estado === "finalizado" && (
        <div className="rounded border border-green-200 bg-green-50 p-3 text-sm text-green-800">
          La redacción está finalizada. El documento ya no se puede modificar.
        </div>
      )}
      {escrito.finalizar_pendiente === 1 && (
        <div className="rounded border border-yellow-200 bg-yellow-50 p-3 text-sm text-yellow-800">
          Se pidió finalizar este escrito, pero todavía no llegó la confirmación. Recargá en unos
          segundos o volvé a abrir la redacción.
        </div>
      )}

      <dl className="grid grid-cols-3 gap-y-2 rounded-xl border border-slate-200 bg-white p-5 text-sm">
        <dt className="text-slate-500">Tipo</dt>
        <dd className="col-span-2 capitalize">{escrito.tipo}</dd>
        <dt className="text-slate-500">Asunto</dt>
        <dd className="col-span-2">{escrito.asunto}</dd>
        <dt className="text-slate-500">Destinatario</dt>
        <dd className="col-span-2">{escrito.destinatario}</dd>
        <dt className="text-slate-500">Creado</dt>
        <dd className="col-span-2">{formatDate(escrito.created_at)}</dd>
        {escrito.finalizado_at && (
          <>
            <dt className="text-slate-500">Finalizado</dt>
            <dd className="col-span-2">{formatDate(escrito.finalizado_at)}</dd>
          </>
        )}
      </dl>

      {eventos && eventos.length > 0 && (
        <details className="rounded-xl border border-slate-200 bg-white p-5">
          <summary className="cursor-pointer font-medium">
            Actividad de la integración con ONLYOFFICE ({eventos.length})
          </summary>
          <p className="mt-2 text-xs text-slate-500">
            Órdenes que la app envió a ONLYOFFICE y avisos que recibió.
          </p>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="text-left text-slate-500">
                <tr>
                  <th className="px-2 py-1">Hora</th>
                  <th className="px-2 py-1 text-right">Transcurrido</th>
                  <th className="px-2 py-1">Origen</th>
                  <th className="px-2 py-1">Status</th>
                  <th className="px-2 py-1">Detalle</th>
                </tr>
              </thead>
              <tbody>
                {eventos.map((ev) => {
                  const t = new Date(ev.momento).getTime()
                  const delta = ((t - inicio) / 1000).toFixed(1)
                  return (
                    <tr key={ev.id} className="border-t border-slate-100">
                      <td className="px-2 py-1 font-mono">
                        {new Date(ev.momento).toLocaleTimeString()}
                      </td>
                      <td className="px-2 py-1 text-right font-mono">{delta}s</td>
                      <td className="px-2 py-1">{ev.origen}</td>
                      <td className="px-2 py-1">{ev.status ?? ""}</td>
                      <td className="px-2 py-1">{ev.detalle}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </article>
  )
}
