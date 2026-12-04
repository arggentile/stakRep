"use client"

import { useState } from "react"
import Link from "next/link"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { pumaApi, rutaMisExpedientes, urlApi, type ConsultaPuma } from "@/lib/puma"
import { useRequireAuth } from "@/lib/use-require-auth"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Paginacion } from "@/components/data-table"
import { extraerPaginaPuma, MisExpedientesTabla } from "@/components/puma/mis-expedientes-tabla"
import { DatosView } from "@/components/datos-view"
import {
  PumaCargando,
  PumaError,
  PumaExpand,
  PumaResultado,
  PumaUrls,
  urlPumaDeError,
} from "@/components/puma-respuesta"

const AYUDA = {
  403: "Tu persona de PUMA no tiene permiso para consultar expedientes.",
  404: "PUMA no encontró expedientes para tu persona.",
}

export default function MisExpedientesPumaPage() {
  const token = useRequireAuth()
  const [busqueda, setBusqueda] = useState("")
  const [caratula, setCaratula] = useState("")
  const [page, setPage] = useState(1)
  const [expand, setExpand] = useState<string[]>([])

  const filtros = { caratula: caratula || undefined, page, expand }
  const consulta = useQuery<ConsultaPuma>({
    queryKey: ["puma", "mis-expedientes", filtros],
    queryFn: () => pumaApi.misExpedientes(filtros),
    enabled: !!token,
    retry: false,
    staleTime: 60_000,
    // Al paginar o filtrar se mantiene el resultado anterior con el velo "Cargando…".
    placeholderData: keepPreviousData,
  })

  const buscar = (e: React.FormEvent) => {
    e.preventDefault()
    setCaratula(busqueda.trim())
    setPage(1)
  }

  const limpiar = () => {
    setBusqueda("")
    setCaratula("")
    setPage(1)
  }

  const cambiarExpand = (v: string[]) => {
    setExpand(v)
    setPage(1)
  }

  return (
    <div className="space-y-6">
      <header className="space-y-4">
        <Link href="/expedientes" className="text-sm text-brand-600 hover:underline">
          ← Volver a expedientes
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold tracking-tight">Mis expedientes en PUMA</h1>
            <p className="mt-1 text-slate-500">
              Expedientes en los que interviene tu persona de PUMA.
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => consulta.refetch()}
            disabled={consulta.isFetching || !token}
          >
            {consulta.isFetching ? "Consultando…" : "Actualizar"}
          </Button>
        </div>
      </header>

      <div className="space-y-3">
        <form onSubmit={buscar} className="flex max-w-xl gap-2">
          <Input
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar por carátula…"
          />
          <Button type="submit" variant="secondary">
            Buscar
          </Button>
          {caratula && (
            <Button type="button" variant="ghost" onClick={limpiar}>
              Limpiar
            </Button>
          )}
        </form>
        <PumaExpand valor={expand} onChange={cambiarExpand} />
      </div>

      <PumaUrls
        urlApi={urlApi(rutaMisExpedientes(filtros))}
        urlPuma={consulta.data?.urlPuma ?? urlPumaDeError(consulta.error)}
        consultando={consulta.isFetching}
      />

      {consulta.isLoading || !token ? (
        <PumaCargando />
      ) : consulta.isError ? (
        <PumaError error={consulta.error} ayuda={AYUDA} />
      ) : (
        <PumaResultado respuesta={consulta.data?.datos}>
          {(datos) => (
            <ListaMisExpedientes
              datos={datos}
              caratula={caratula}
              page={page}
              setPage={setPage}
              cargando={consulta.isPlaceholderData}
            />
          )}
        </PumaResultado>
      )}
    </div>
  )
}

/**
 * PUMA pagina del lado del servidor. Con `paginado` en la respuesta se sabe el total; si no
 * viene, "Siguiente" se habilita mientras la página actual traiga resultados.
 */
function ListaMisExpedientes({
  datos,
  caratula,
  page,
  setPage,
  cargando,
}: {
  datos: unknown
  caratula: string
  page: number
  setPage: (p: number) => void
  cargando: boolean
}) {
  const pagina = extraerPaginaPuma(datos)
  if (!pagina) return <DatosView valor={datos} />
  const { items, paginado } = pagina

  if (items.length === 0)
    return (
      <div className="space-y-4">
        <div className="rounded-lg border border-dashed p-10 text-center text-muted-foreground">
          {page > 1
            ? "No hay más expedientes."
            : caratula
              ? `Ningún expediente coincide con “${caratula}”.`
              : "No tenés expedientes en PUMA."}
        </div>
        {page > 1 && (
          <PaginacionPuma page={page} setPage={setPage} hayMas={false} cargando={cargando} />
        )}
      </div>
    )

  const hayMas = paginado ? paginado.currentPage < paginado.pageCount : true
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        {paginado
          ? `${paginado.totalCount} expedientes en total · página ${paginado.currentPage} de ${paginado.pageCount}`
          : `${items.length} expedientes en la página ${page}`}
        {caratula && <> · carátula “{caratula}”</>}
      </p>
      <MisExpedientesTabla items={items} actualizando={cargando} />
      <PaginacionPuma
        page={page}
        setPage={setPage}
        hayMas={hayMas}
        total={paginado?.pageCount}
        cargando={cargando}
      />
    </div>
  )
}

function PaginacionPuma({
  page,
  setPage,
  hayMas,
  total,
  cargando,
}: {
  page: number
  setPage: (p: number) => void
  hayMas: boolean
  total?: number
  cargando: boolean
}) {
  return (
    <Paginacion
      pagina={page}
      total={total}
      hayAnterior={page > 1}
      hayMas={hayMas}
      cargando={cargando}
      onAnterior={() => setPage(page - 1)}
      onSiguiente={() => setPage(page + 1)}
    />
  )
}
