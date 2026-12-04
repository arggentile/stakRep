"use client"

import { use, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { expedientesApi, rutaDetallePuma } from "@/lib/expedientes"
import { urlApi, type ConsultaPuma } from "@/lib/puma"
import { useRequireAuth } from "@/lib/use-require-auth"
import {
  PumaCargando,
  PumaError,
  PumaExpand,
  PumaHeader,
  PumaResultado,
  PumaUrls,
  urlPumaDeError,
} from "@/components/puma-respuesta"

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

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PumaHeader
        expedienteId={expedienteId}
        token={token}
        titulo="Detalle en PUMA"
        actualizando={detalle.isFetching}
        onActualizar={() => detalle.refetch()}
      />

      <PumaExpand valor={expand} onChange={setExpand} />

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
