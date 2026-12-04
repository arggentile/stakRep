"use client"

import { use, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { expedientesApi, rutaDetallePuma, urlApi, type ConsultaPuma } from "@/lib/expedientes"
import { useRequireAuth } from "@/lib/use-require-auth"
import {
  PumaCargando,
  PumaError,
  PumaHeader,
  PumaResultado,
  PumaUrls,
  urlPumaDeError,
} from "@/components/puma-respuesta"

const EXPANSIONES = [
  { valor: "intervinientes", texto: "Intervinientes" },
  { valor: "computo_pena", texto: "Cómputo de pena" },
] as const

export default function ExpedientePumaPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  const expedienteId = Number(id)
  const token = useRequireAuth()
  const [expand, setExpand] = useState<string[]>([])

  const detalle = useQuery<ConsultaPuma>({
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
      <PumaHeader
        expedienteId={expedienteId}
        token={token}
        titulo="Detalle en PUMA"
        actualizando={detalle.isFetching}
        onActualizar={() => detalle.refetch()}
      />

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

      <PumaUrls
        urlApi={urlApi(rutaDetallePuma(expedienteId, expand))}
        urlPuma={detalle.data?.urlPuma ?? urlPumaDeError(detalle.error)}
        consultando={detalle.isFetching}
      />

      {detalle.isLoading || !token ? (
        <PumaCargando />
      ) : detalle.isError ? (
        <PumaError error={detalle.error} />
      ) : (
        <PumaResultado respuesta={detalle.data?.datos} />
      )}
    </div>
  )
}
