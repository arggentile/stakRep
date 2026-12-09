"use client"

import { useMemo, useState } from "react"
import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import { expedientesApi, rutaMovimientosPuma } from "@/lib/expedientes"
import { pantallaArchivo, urlApi, type ConsultaPuma } from "@/lib/puma"
import { encontrarArchivos } from "@/lib/archivo-puma"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { DatosView, extraerLista } from "@/components/datos-view"
import {
  PumaCargando,
  PumaError,
  PumaResultado,
  PumaUrls,
  urlPumaDeError,
} from "@/components/puma-respuesta"

/** Pestaña "Movimientos en PUMA" de la ficha del expediente. */
export function PumaMovimientos({ expedienteId }: { expedienteId: number }) {
  const movimientos = useQuery<ConsultaPuma>({
    queryKey: ["expediente", expedienteId, "puma-movimientos"],
    queryFn: () => expedientesApi.movimientosPuma(expedienteId),
    retry: false,
    staleTime: 60_000,
  })

  return (
    <div className="space-y-6">
      <div className="flex justify-end">
        <Button
          variant="secondary"
          size="sm"
          onClick={() => movimientos.refetch()}
          disabled={movimientos.isFetching}
        >
          {movimientos.isFetching ? "Consultando…" : "Actualizar"}
        </Button>
      </div>

      <PumaUrls
        urlApi={urlApi(rutaMovimientosPuma(expedienteId))}
        urlPuma={movimientos.data?.urlPuma ?? urlPumaDeError(movimientos.error)}
        consultando={movimientos.isFetching}
      />

      {movimientos.isLoading ? (
        <PumaCargando />
      ) : movimientos.isError ? (
        <PumaError error={movimientos.error} />
      ) : (
        <PumaResultado respuesta={movimientos.data?.datos}>
          {(datos) => (
            <div className="space-y-6">
              <ArchivosDeMovimientos datos={datos} expedienteId={expedienteId} />
              <ListaMovimientos datos={datos} />
            </div>
          )}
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

/** Links a los archivos que aparecen en los movimientos (objetos con `id_archivo`). */
function ArchivosDeMovimientos({ datos, expedienteId }: { datos: unknown; expedienteId: number }) {
  const archivos = useMemo(() => encontrarArchivos(datos), [datos])
  if (archivos.length === 0) return null
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-700">
        Archivos <span className="font-normal text-slate-400">({archivos.length})</span>
      </h2>
      <ul className="mt-3 divide-y divide-slate-100">
        {archivos.map((a) => (
          <li
            key={`${a.idMovimiento}/${a.idArchivo}`}
            className="flex items-center justify-between gap-3 py-2"
          >
            <div className="min-w-0">
              <p className="truncate text-sm text-slate-900">{a.etiqueta}</p>
              <p className="text-xs text-slate-500">
                Movimiento {a.idMovimiento} · archivo {a.idArchivo}
                {a.principal && " · principal"}
              </p>
            </div>
            <Link
              href={pantallaArchivo(a, expedienteId)}
              className="shrink-0 text-sm font-medium text-brand-600 hover:text-brand-700"
            >
              Ver archivo →
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
