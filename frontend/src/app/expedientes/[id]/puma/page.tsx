"use client"

import { use, useState } from "react"
import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import { ApiError } from "@/lib/api"
import { expedientesApi, type Expediente } from "@/lib/expedientes"
import { useRequireAuth } from "@/lib/use-require-auth"
import { Button } from "@/components/ui/button"
import { DatosView } from "@/components/datos-view"

const EXPANSIONES = [
  { valor: "intervinientes", texto: "Intervinientes" },
  { valor: "computo_pena", texto: "Cómputo de pena" },
] as const

export default function ExpedientePumaPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  const expedienteId = Number(id)
  const token = useRequireAuth()
  const [expand, setExpand] = useState<string[]>([])
  const [verJson, setVerJson] = useState(false)

  const { data: exp } = useQuery<Expediente>({
    queryKey: ["expediente", expedienteId],
    queryFn: () => expedientesApi.obtener(expedienteId),
    enabled: !!token,
    retry: false,
  })

  const detalle = useQuery<unknown>({
    queryKey: ["expediente", expedienteId, "puma-detalle", expand],
    queryFn: () => expedientesApi.detallePuma(expedienteId, expand),
    enabled: !!token,
    retry: false,
    staleTime: 60_000,
  })

  const alternar = (valor: string) =>
    setExpand((prev) =>
      prev.includes(valor) ? prev.filter((v) => v !== valor) : [...prev, valor].sort(),
    )

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header>
        <Link href={`/expedientes/${expedienteId}`} className="text-sm text-brand-600 hover:underline">
          ← Volver al expediente
        </Link>
        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div>
            <span className="inline-block rounded bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
              Expediente #{expedienteId}
            </span>
            <h1 className="mt-2 text-3xl font-bold tracking-tight">Detalle en PUMA</h1>
            {exp && (
              <p className="mt-2 font-mono text-xs text-slate-500">{exp.id_expediente_puma}</p>
            )}
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => detalle.refetch()}
            disabled={detalle.isFetching || !token}
          >
            {detalle.isFetching ? "Consultando…" : "Actualizar"}
          </Button>
        </div>
      </header>

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-slate-500">Incluir:</span>
        {EXPANSIONES.map((e) => {
          const activo = expand.includes(e.valor)
          return (
            <button
              key={e.valor}
              type="button"
              onClick={() => alternar(e.valor)}
              aria-pressed={activo}
              className={
                "rounded-full border px-3 py-1 text-sm transition " +
                (activo
                  ? "border-brand-500 bg-brand-500 text-white"
                  : "border-slate-300 bg-white text-slate-700 hover:border-slate-400")
              }
            >
              {e.texto}
            </button>
          )
        })}
      </div>

      {detalle.isLoading || !token ? (
        <Cargando />
      ) : detalle.isError ? (
        <ErrorPuma error={detalle.error} />
      ) : (
        <Resultado respuesta={detalle.data} verJson={verJson} setVerJson={setVerJson} />
      )}
    </div>
  )
}

function Cargando() {
  return (
    <div className="space-y-3" aria-busy="true">
      <p className="text-sm text-slate-500">Consultando PUMA…</p>
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-20 animate-pulse rounded-xl bg-slate-100" />
      ))}
    </div>
  )
}

function ErrorPuma({ error }: { error: unknown }) {
  const status = error instanceof ApiError ? error.status : 0
  const mensaje = error instanceof Error ? error.message : "Error consultando PUMA"
  const ayuda: Record<number, string> = {
    400: "Pedile a un administrador que asigne tu persona de PUMA a tu usuario.",
    403: "Tu persona de PUMA no tiene permiso para ver este expediente.",
    404: "Revisá que el ID de PUMA del expediente sea correcto.",
    503: "La conexión con PUMA no está configurada en este servidor.",
  }
  return (
    <div className="rounded-xl border border-red-200 bg-red-50 p-5">
      <p className="font-medium text-red-800">{mensaje}</p>
      <p className="mt-1 text-sm text-red-700">
        {ayuda[status] ?? "PUMA no respondió correctamente. Probá de nuevo en unos minutos."}
      </p>
    </div>
  )
}

function Resultado({
  respuesta,
  verJson,
  setVerJson,
}: {
  respuesta: unknown
  verJson: boolean
  setVerJson: (v: boolean) => void
}) {
  // PUMA suele responder {success, data, message}; si no, se muestra todo tal cual.
  const sobre =
    typeof respuesta === "object" && respuesta !== null && !Array.isArray(respuesta)
      ? (respuesta as Record<string, unknown>)
      : null
  const fallo = sobre?.success === false
  const mensaje = typeof sobre?.message === "string" ? sobre.message : null
  const datos = sobre && "data" in sobre ? sobre.data : respuesta

  return (
    <div className="space-y-4">
      {fallo && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          PUMA respondió sin éxito{mensaje ? `: ${mensaje}` : "."}
        </div>
      )}

      {!fallo && <DatosView valor={datos} />}

      <div className="border-t border-slate-200 pt-4">
        <Button variant="ghost" size="sm" onClick={() => setVerJson(!verJson)}>
          {verJson ? "Ocultar respuesta cruda" : "Ver respuesta cruda (JSON)"}
        </Button>
        {verJson && (
          <pre className="mt-3 max-h-[32rem] overflow-auto rounded-lg bg-slate-900 p-4 text-xs text-slate-100">
            {JSON.stringify(respuesta, null, 2)}
          </pre>
        )}
      </div>
    </div>
  )
}
