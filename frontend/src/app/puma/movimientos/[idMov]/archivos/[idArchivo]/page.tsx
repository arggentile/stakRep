"use client"

import { Suspense, use, useEffect, useMemo, useState } from "react"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { useQuery } from "@tanstack/react-query"
import {
  pumaApi,
  rutaArchivoMovimiento,
  urlApi,
  type ConsultaPuma,
  type ParamsArchivoMovimiento,
} from "@/lib/puma"
import {
  detectarArchivo,
  formatearTamano,
  nombreDescarga,
  tipoPorContenido,
  type ArchivoDetectado,
} from "@/lib/archivo-puma"
import { useRequireAuth } from "@/lib/use-require-auth"
import { Button } from "@/components/ui/button"
import {
  PumaCargando,
  PumaError,
  PumaResultado,
  PumaUrls,
  urlPumaDeError,
} from "@/components/puma-respuesta"

const AYUDA = {
  403: "Tu persona de PUMA no tiene acceso a este archivo.",
  404: "PUMA no encontró el archivo. Revisá el movimiento y el ID de archivo.",
}

type Params = { idMov: string; idArchivo: string }

export default function ArchivoMovimientoPage({ params }: { params: Promise<Params> }) {
  const p = use(params)
  // useSearchParams necesita un Suspense alrededor en Next 15.
  return (
    <Suspense fallback={<PumaCargando />}>
      <ArchivoMovimiento idMov={decodeURIComponent(p.idMov)} idArchivo={decodeURIComponent(p.idArchivo)} />
    </Suspense>
  )
}

function ArchivoMovimiento({ idMov, idArchivo }: { idMov: string; idArchivo: string }) {
  const token = useRequireAuth()
  const sp = useSearchParams()
  const expedienteId = Number(sp.get("expediente")) || null

  const parametros: ParamsArchivoMovimiento = {
    idMovimiento: idMov,
    idArchivo,
    principal: sp.get("principal") === "1",
    idNotificacion: sp.get("notificacion"),
  }

  const consulta = useQuery<ConsultaPuma>({
    queryKey: ["puma", "archivo", parametros],
    queryFn: () => pumaApi.archivoMovimiento(parametros),
    enabled: !!token,
    retry: false,
    staleTime: 5 * 60_000,
  })

  const volver = expedienteId
    ? { href: `/expedientes/${expedienteId}/puma/movimientos`, texto: "← Volver a los movimientos" }
    : { href: "/puma/mis-expedientes", texto: "← Volver a mis expedientes en PUMA" }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header className="space-y-4">
        <Link href={volver.href} className="text-sm text-brand-600 hover:underline">
          {volver.texto}
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap gap-2">
              <span className="inline-block rounded bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
                Movimiento {idMov}
              </span>
              {parametros.principal && (
                <span className="inline-block rounded bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                  Archivo principal
                </span>
              )}
            </div>
            <h1 className="mt-2 text-3xl font-bold tracking-tight">Archivo {idArchivo}</h1>
            {parametros.idNotificacion && (
              <p className="mt-1 text-sm text-slate-500">Notificación {parametros.idNotificacion}</p>
            )}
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

      <PumaUrls
        urlApi={urlApi(rutaArchivoMovimiento(parametros))}
        urlPuma={consulta.data?.urlPuma ?? urlPumaDeError(consulta.error)}
        consultando={consulta.isFetching}
      />

      {consulta.isLoading || !token ? (
        <PumaCargando />
      ) : consulta.isError ? (
        <PumaError error={consulta.error} ayuda={AYUDA} />
      ) : (
        <PumaResultado respuesta={consulta.data?.datos}>
          {(datos) => <VistaArchivo datos={datos} />}
        </PumaResultado>
      )}
    </div>
  )
}

function VistaArchivo({ datos }: { datos: unknown }) {
  const archivo = useMemo(() => detectarArchivo(datos), [datos])
  if (!archivo)
    return (
      <div className="space-y-4">
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          No encontré el contenido del archivo en la respuesta de PUMA. Abajo está la respuesta
          completa.
        </div>
      </div>
    )
  return <Previsualizacion archivo={archivo} />
}

function Previsualizacion({ archivo }: { archivo: ArchivoDetectado }) {
  const tipo = tipoPorContenido(archivo.bytes)
  const nombre = nombreDescarga(archivo, tipo)
  const [url, setUrl] = useState<string | null>(null)

  useEffect(() => {
    // Tipo del blob: el detectado por contenido, o binario genérico (nunca el declarado).
    const blob = new Blob([archivo.bytes as BlobPart], { type: tipo ?? "application/octet-stream" })
    const u = URL.createObjectURL(blob)
    setUrl(u)
    return () => URL.revokeObjectURL(u)
  }, [archivo, tipo])

  return (
    <div className="space-y-4">
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-900">{nombre}</p>
          <p className="mt-0.5 text-xs text-slate-500">
            {formatearTamano(archivo.bytes.length)}
            {" · "}
            {tipo ?? "tipo no reconocido"}
            {archivo.mimeDeclarado && archivo.mimeDeclarado !== tipo && (
              <> · PUMA declara {archivo.mimeDeclarado}</>
            )}
            {" · campo "}
            <code>{archivo.campo}</code>
          </p>
        </div>
        {url && (
          <a href={url} download={nombre}>
            <Button size="sm">Descargar</Button>
          </a>
        )}
      </section>

      {!url ? null : tipo === "application/pdf" ? (
        <iframe
          src={url}
          title={nombre}
          className="h-[80vh] w-full rounded-xl border border-slate-200 bg-white"
        />
      ) : tipo?.startsWith("image/") ? (
        <div className="flex justify-center rounded-xl border border-slate-200 bg-slate-50 p-4">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt={nombre} className="max-h-[80vh] max-w-full object-contain" />
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center text-slate-600">
          No hay vista previa para este tipo de archivo. Podés descargarlo.
        </div>
      )}
    </div>
  )
}
