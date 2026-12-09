"use client"

import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { expedientesApi, rutaDetallePuma } from "@/lib/expedientes"
import { urlApi, type ConsultaPuma } from "@/lib/puma"
import { Button } from "@/components/ui/button"
import {
  PumaCargando,
  PumaError,
  PumaExpand,
  PumaResultado,
  PumaUrls,
  urlPumaDeError,
} from "@/components/puma-respuesta"

/** Clave de la consulta del detalle en PUMA (la comparte el encabezado del expediente). */
export function claveDetallePuma(expedienteId: number, expand: string[]) {
  return ["expediente", expedienteId, "puma-detalle", expand] as const
}

/** Pestaña "Detalle en PUMA" de la ficha del expediente. */
export function PumaDetalle({ expedienteId }: { expedienteId: number }) {
  const [expand, setExpand] = useState<string[]>([])

  const detalle = useQuery<ConsultaPuma>({
    queryKey: claveDetallePuma(expedienteId, expand),
    queryFn: () => expedientesApi.detallePuma(expedienteId, expand),
    retry: false,
    staleTime: 60_000,
  })

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PumaExpand valor={expand} onChange={setExpand} />
        <Button
          variant="secondary"
          size="sm"
          onClick={() => detalle.refetch()}
          disabled={detalle.isFetching}
        >
          {detalle.isFetching ? "Consultando…" : "Actualizar"}
        </Button>
      </div>

      <PumaUrls
        urlApi={urlApi(rutaDetallePuma(expedienteId, expand))}
        urlPuma={detalle.data?.urlPuma ?? urlPumaDeError(detalle.error)}
        consultando={detalle.isFetching}
      />

      {detalle.isLoading ? (
        <PumaCargando />
      ) : detalle.isError ? (
        <PumaError error={detalle.error} />
      ) : (
        <PumaResultado respuesta={detalle.data?.datos} />
      )}
    </div>
  )
}
