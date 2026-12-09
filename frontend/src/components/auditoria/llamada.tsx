"use client"

import { useState } from "react"
import type { AuditLlamada } from "@/lib/auditoria"
import { cn, formatBytes } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { MetodoBadge, StatusBadge } from "@/components/auditoria/elementos"

const SERVICIOS: Record<string, string> = { puma: "PUMA", onlyoffice: "ONLYOFFICE" }

export function nombreServicio(servicio: string): string {
  return SERVICIOS[servicio] ?? servicio
}

export function ServicioBadge({ servicio }: { servicio: string }) {
  return <Badge variant="neutro">{nombreServicio(servicio)}</Badge>
}

/** Status del llamado; sin status = no hubo respuesta (timeout, error de red). */
export function StatusLlamada({ status }: { status: number | null }) {
  if (status === null) return <Badge variant="destructive">Sin respuesta</Badge>
  return <StatusBadge status={status} />
}

/** Un llamado a un servicio externo con su request y su respuesta completos. */
export function LlamadaDetalle({ llamada }: { llamada: AuditLlamada }) {
  const truncado =
    llamada.response_body !== null &&
    llamada.response_size !== null &&
    new TextEncoder().encode(llamada.response_body).length < llamada.response_size

  return (
    <Card>
      <CardHeader className="space-y-2 pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <ServicioBadge servicio={llamada.servicio} />
          <MetodoBadge method={llamada.method} />
          <StatusLlamada status={llamada.status_code} />
          <span className="text-sm tabular-nums text-muted-foreground">{llamada.duration_ms} ms</span>
          {llamada.response_size !== null && (
            <span className="text-sm text-muted-foreground">· {formatBytes(llamada.response_size)}</span>
          )}
        </div>
        <UrlCopiable url={llamada.url} />
      </CardHeader>
      <CardContent className="grid gap-4 lg:grid-cols-2">
        <Panel titulo="Request" headers={llamada.request_headers}>
          <Cuerpo texto={llamada.request_body} vacio="Sin body." />
        </Panel>
        <Panel titulo="Respuesta" headers={llamada.response_headers}>
          {llamada.error ? (
            <p className="rounded-md border border-red-200 bg-red-50 p-3 font-mono text-xs text-red-800">
              {llamada.error}
            </p>
          ) : (
            <Cuerpo
              texto={llamada.response_body}
              vacio={
                llamada.response_size
                  ? `Contenido binario (${formatBytes(llamada.response_size)}): no se guarda.`
                  : "Sin body."
              }
              aviso={
                truncado
                  ? `Truncado: se guardaron los primeros caracteres de ${formatBytes(llamada.response_size ?? 0)}.`
                  : undefined
              }
            />
          )}
        </Panel>
      </CardContent>
    </Card>
  )
}

function UrlCopiable({ url }: { url: string }) {
  const [copiado, setCopiado] = useState(false)
  const copiar = async () => {
    await navigator.clipboard.writeText(url)
    setCopiado(true)
    setTimeout(() => setCopiado(false), 1500)
  }
  return (
    <div className="flex items-start gap-2">
      <code className="flex-1 break-all rounded-md bg-muted px-3 py-2 font-mono text-xs">{url}</code>
      <Button variant="ghost" size="sm" onClick={copiar} className="shrink-0">
        {copiado ? "¡Copiado!" : "Copiar"}
      </Button>
    </div>
  )
}

function Panel({
  titulo,
  headers,
  children,
}: {
  titulo: string
  headers: Record<string, string> | null
  children: React.ReactNode
}) {
  const filas = Object.entries(headers ?? {})
  return (
    <section className="min-w-0 space-y-2">
      <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{titulo}</h3>
      {filas.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm">Headers ({filas.length})</summary>
          <table className="mt-2 w-full text-xs">
            <tbody>
              {filas.map(([k, v]) => (
                <tr key={k} className="border-t align-top">
                  <td className="whitespace-nowrap py-1 pr-3 font-mono text-muted-foreground">{k}</td>
                  <td className="break-all py-1 font-mono">{v}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
      {children}
    </section>
  )
}

/** Body como texto; si es JSON válido lo muestra indentado. */
function Cuerpo({ texto, vacio, aviso }: { texto: string | null; vacio: string; aviso?: string }) {
  if (texto === null) return <p className="text-sm text-muted-foreground">{vacio}</p>
  return (
    <div className="space-y-1">
      {aviso && <p className="text-xs text-amber-700">{aviso}</p>}
      <pre
        className={cn(
          "max-h-[32rem] overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100",
          "whitespace-pre-wrap break-all",
        )}
      >
        {indentar(texto)}
      </pre>
    </div>
  )
}

function indentar(texto: string): string {
  try {
    return JSON.stringify(JSON.parse(texto), null, 2)
  } catch {
    return texto
  }
}
