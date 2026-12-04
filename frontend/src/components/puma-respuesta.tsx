"use client"

import { useState } from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useQuery } from "@tanstack/react-query"
import { ApiError } from "@/lib/api"
import { expedientesApi, type Expediente } from "@/lib/expedientes"
import { HEADER_URL_PUMA } from "@/lib/puma"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { DatosView } from "@/components/datos-view"

/** Encabezado común de las pantallas de PUMA de un expediente (volver, título, pestañas). */
export function PumaHeader({
  expedienteId,
  token,
  titulo,
  actualizando,
  onActualizar,
}: {
  expedienteId: number
  token: string | null
  titulo: string
  actualizando: boolean
  onActualizar: () => void
}) {
  const { data: exp } = useQuery<Expediente>({
    queryKey: ["expediente", expedienteId],
    queryFn: () => expedientesApi.obtener(expedienteId),
    enabled: !!token,
    retry: false,
  })

  return (
    <header className="space-y-4">
      <Link href={`/expedientes/${expedienteId}`} className="text-sm text-brand-600 hover:underline">
        ← Volver al expediente
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="inline-block rounded bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
            Expediente #{expedienteId}
          </span>
          <h1 className="mt-2 text-3xl font-bold tracking-tight">{titulo}</h1>
          {exp && <p className="mt-2 font-mono text-xs text-slate-500">{exp.id_expediente_puma}</p>}
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={onActualizar}
          disabled={actualizando || !token}
        >
          {actualizando ? "Consultando…" : "Actualizar"}
        </Button>
      </div>
      <PumaTabs expedienteId={expedienteId} />
    </header>
  )
}

function PumaTabs({ expedienteId }: { expedienteId: number }) {
  const pathname = usePathname()
  const base = `/expedientes/${expedienteId}/puma`
  const tabs = [
    { href: base, texto: "Detalle" },
    { href: `${base}/movimientos`, texto: "Movimientos" },
  ]
  return (
    <nav className="flex gap-1 border-b border-slate-200">
      {tabs.map((t) => {
        const activo = pathname === t.href
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={activo ? "page" : undefined}
            className={cn(
              "-mb-px border-b-2 px-4 py-2 text-sm font-medium transition",
              activo
                ? "border-brand-600 text-brand-700"
                : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-700",
            )}
          >
            {t.texto}
          </Link>
        )
      })}
    </nav>
  )
}

/** URL de PUMA que viene en el header de una respuesta de error del backend, si la hay. */
export function urlPumaDeError(error: unknown): string | null {
  return error instanceof ApiError ? (error.headers?.get(HEADER_URL_PUMA) ?? null) : null
}

/** Las dos URLs de la consulta: navegador → backend y backend → PUMA. */
export function PumaUrls({
  urlApi,
  urlPuma,
  consultando,
}: {
  urlApi: string
  urlPuma: string | null
  consultando: boolean
}) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-700">Consulta</h2>
      <dl className="mt-3 space-y-3">
        <FilaUrl
          etiqueta="Llamada al backend"
          detalle="navegador → API"
          url={urlApi}
          vacio=""
        />
        <FilaUrl
          etiqueta="Consulta a PUMA"
          detalle="API → PUMA"
          url={urlPuma}
          vacio={consultando ? "Esperando respuesta…" : "No se llegó a consultar PUMA."}
        />
      </dl>
      <p className="mt-3 text-xs text-slate-400">
        Por seguridad, la apikey de PUMA se muestra como <code>***</code>.
      </p>
    </section>
  )
}

function FilaUrl({
  etiqueta,
  detalle,
  url,
  vacio,
}: {
  etiqueta: string
  detalle: string
  url: string | null
  vacio: string
}) {
  const [copiado, setCopiado] = useState(false)
  const copiar = async () => {
    if (!url) return
    await navigator.clipboard.writeText(url)
    setCopiado(true)
    setTimeout(() => setCopiado(false), 1500)
  }
  return (
    <div>
      <dt className="flex items-baseline gap-2 text-xs font-medium uppercase tracking-wide text-slate-500">
        {etiqueta}
        <span className="font-normal normal-case tracking-normal text-slate-400">{detalle}</span>
      </dt>
      <dd className="mt-1 flex items-start gap-2">
        {url ? (
          <>
            <code className="flex-1 break-all rounded-md bg-slate-50 px-3 py-2 font-mono text-xs text-slate-800">
              <span className="mr-2 rounded bg-emerald-100 px-1.5 py-0.5 font-semibold text-emerald-700">
                GET
              </span>
              {url}
            </code>
            <Button variant="ghost" size="sm" onClick={copiar} className="shrink-0">
              {copiado ? "¡Copiado!" : "Copiar"}
            </Button>
          </>
        ) : (
          <p className="text-sm text-slate-400">{vacio}</p>
        )}
      </dd>
    </div>
  )
}

export const EXPANSIONES_PUMA = [
  { valor: "intervinientes", texto: "Intervinientes" },
  { valor: "computo_pena", texto: "Cómputo de pena" },
] as const

/** Botones para elegir qué `expand` pedirle a PUMA. */
export function PumaExpand({
  valor,
  onChange,
}: {
  valor: string[]
  onChange: (v: string[]) => void
}) {
  const alternar = (x: string) =>
    onChange(valor.includes(x) ? valor.filter((v) => v !== x) : [...valor, x].sort())
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-sm text-slate-500">Incluir:</span>
      {EXPANSIONES_PUMA.map((e) => {
        const activo = valor.includes(e.valor)
        return (
          <button
            key={e.valor}
            type="button"
            onClick={() => alternar(e.valor)}
            aria-pressed={activo}
            className={cn(
              "rounded-full border px-3 py-1 text-sm transition",
              activo
                ? "border-brand-500 bg-brand-500 text-white"
                : "border-slate-300 bg-white text-slate-700 hover:border-slate-400",
            )}
          >
            {e.texto}
          </button>
        )
      })}
    </div>
  )
}

export function PumaCargando() {
  return (
    <div className="space-y-3" aria-busy="true">
      <p className="text-sm text-slate-500">Consultando PUMA…</p>
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-20 animate-pulse rounded-xl bg-slate-100" />
      ))}
    </div>
  )
}

/** `ayuda` reemplaza el texto de ayuda para algún status puntual. */
export function PumaError({
  error,
  ayuda: ayudaPropia,
}: {
  error: unknown
  ayuda?: Partial<Record<number, string>>
}) {
  const status = error instanceof ApiError ? error.status : 0
  const mensaje = error instanceof Error ? error.message : "Error consultando PUMA"
  const ayuda: Partial<Record<number, string>> = {
    400: "Pedile a un administrador que asigne tu persona de PUMA a tu usuario.",
    403: "Tu persona de PUMA no tiene permiso para ver este expediente.",
    404: "Revisá que el ID de PUMA del expediente sea correcto.",
    503: "La conexión con PUMA no está configurada en este servidor.",
    ...ayudaPropia,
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

/**
 * PUMA suele responder {success, data, message}. Si `success === false` muestra el aviso;
 * si no, pasa `data` (o la respuesta entera si no hay sobre) a `children`.
 */
export function PumaResultado({
  respuesta,
  children,
}: {
  respuesta: unknown
  children?: (datos: unknown) => React.ReactNode
}) {
  const [verJson, setVerJson] = useState(false)
  const sobre =
    typeof respuesta === "object" && respuesta !== null && !Array.isArray(respuesta)
      ? (respuesta as Record<string, unknown>)
      : null
  const fallo = sobre?.success === false
  const mensaje = typeof sobre?.message === "string" ? sobre.message : null
  const datos = sobre && "data" in sobre ? sobre.data : respuesta

  return (
    <div className="space-y-4">
      {fallo ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          PUMA respondió sin éxito{mensaje ? `: ${mensaje}` : "."}
        </div>
      ) : children ? (
        children(datos)
      ) : (
        <DatosView valor={datos} />
      )}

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
