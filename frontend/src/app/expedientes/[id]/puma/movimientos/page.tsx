"use client"

import { use, useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import {
  expedientesApi,
  rutaMovimientosPuma,
  urlApi,
  type ConsultaPuma,
} from "@/lib/expedientes"
import { useRequireAuth } from "@/lib/use-require-auth"
import { Input } from "@/components/ui/input"
import { DatosView } from "@/components/datos-view"
import {
  PumaCargando,
  PumaError,
  PumaHeader,
  PumaResultado,
  PumaUrls,
  urlPumaDeError,
} from "@/components/puma-respuesta"

export default function ExpedienteMovimientosPumaPage({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  const { id } = use(params)
  const expedienteId = Number(id)
  const token = useRequireAuth()

  const movimientos = useQuery<ConsultaPuma>({
    queryKey: ["expediente", expedienteId, "puma-movimientos"],
    queryFn: () => expedientesApi.movimientosPuma(expedienteId),
    enabled: !!token,
    retry: false,
    staleTime: 60_000,
  })

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PumaHeader
        expedienteId={expedienteId}
        token={token}
        titulo="Movimientos en PUMA"
        actualizando={movimientos.isFetching}
        onActualizar={() => movimientos.refetch()}
      />

      <PumaUrls
        urlApi={urlApi(rutaMovimientosPuma(expedienteId))}
        urlPuma={movimientos.data?.urlPuma ?? urlPumaDeError(movimientos.error)}
        consultando={movimientos.isFetching}
      />

      {movimientos.isLoading || !token ? (
        <PumaCargando />
      ) : movimientos.isError ? (
        <PumaError error={movimientos.error} />
      ) : (
        <PumaResultado respuesta={movimientos.data?.datos}>
          {(datos) => <ListaMovimientos datos={datos} />}
        </PumaResultado>
      )}
    </div>
  )
}

/**
 * La forma exacta de la respuesta no está documentada. Si `datos` es una lista (o un objeto
 * con una única clave que es una lista, p. ej. {movimientos: [...]}) se agrega un buscador por texto;
 * en cualquier otro caso se muestra tal cual.
 */
function ListaMovimientos({ datos }: { datos: unknown }) {
  const [filtro, setFiltro] = useState("")
  const lista = useMemo(() => extraerLista(datos), [datos])

  const filtrados = useMemo(() => {
    if (!lista) return null
    const q = filtro.trim().toLowerCase()
    if (!q) return lista
    return lista.filter((m) => JSON.stringify(m).toLowerCase().includes(q))
  }, [lista, filtro])

  if (!lista || !filtrados) return <DatosView valor={datos} />

  if (lista.length === 0)
    return (
      <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center text-slate-600">
        El expediente no tiene movimientos en PUMA.
      </div>
    )

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-500">
          {filtro.trim()
            ? `${filtrados.length} de ${lista.length} movimientos`
            : `${lista.length} movimientos`}
        </p>
        <Input
          value={filtro}
          onChange={(e) => setFiltro(e.target.value)}
          placeholder="Filtrar movimientos…"
          className="max-w-xs"
        />
      </div>
      {filtrados.length > 0 ? (
        <DatosView valor={filtrados} />
      ) : (
        <p className="text-sm text-slate-500">Ningún movimiento coincide con el filtro.</p>
      )}
    </div>
  )
}

function extraerLista(datos: unknown): unknown[] | null {
  if (Array.isArray(datos)) return datos
  // Solo un sobre de una única clave ({movimientos: [...]}): si hubiera más campos,
  // extraer la lista los escondería.
  if (typeof datos === "object" && datos !== null) {
    const valores = Object.values(datos)
    if (valores.length === 1 && Array.isArray(valores[0])) return valores[0]
  }
  return null
}
