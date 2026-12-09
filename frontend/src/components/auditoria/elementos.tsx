"use client"

import Link from "next/link"
import type { AuditCambio, Cambios, UsuarioResumen } from "@/lib/auditoria"
import { mostrarValor } from "@/lib/auditoria"
import { cn } from "@/lib/utils"
import { Badge, type BadgeProps } from "@/components/ui/badge"

const VARIANTE_METODO: Record<string, BadgeProps["variant"]> = {
  GET: "neutro",
  POST: "exito",
  PUT: "info",
  PATCH: "info",
  DELETE: "destructive",
}

export function MetodoBadge({ method }: { method: string }) {
  return (
    <Badge variant={VARIANTE_METODO[method] ?? "neutro"} className="font-mono text-[11px]">
      {method}
    </Badge>
  )
}

export function StatusBadge({ status }: { status: number }) {
  const variante: BadgeProps["variant"] =
    status >= 500 ? "destructive" : status >= 400 ? "advertencia" : "exito"
  return (
    <Badge variant={variante} className="font-mono text-[11px]">
      {status}
    </Badge>
  )
}

const ACCION_TRAIL: Record<AuditCambio["action"], { texto: string; variante: BadgeProps["variant"] }> = {
  create: { texto: "Alta", variante: "exito" },
  update: { texto: "Modificación", variante: "info" },
  delete: { texto: "Baja", variante: "destructive" },
}

export function AccionTrailBadge({ action }: { action: AuditCambio["action"] }) {
  const { texto, variante } = ACCION_TRAIL[action]
  return <Badge variant={variante}>{texto}</Badge>
}

export function UsuarioCelda({ user }: { user: UsuarioResumen | null }) {
  if (!user) return <span className="text-muted-foreground">Anónimo / sistema</span>
  return (
    <div className="leading-tight">
      <p className="font-medium">{user.name}</p>
      <p className="text-xs text-muted-foreground">{user.email}</p>
    </div>
  )
}

/** `post #12`: tabla y PK del objeto afectado. */
export function ObjetoCelda({ model, modelId }: { model: string | null; modelId: string | null }) {
  if (!model) return <span className="text-muted-foreground">—</span>
  return (
    <span className="whitespace-nowrap font-mono text-xs">
      {model}
      {modelId && <span className="text-muted-foreground"> #{modelId.length > 12 ? `${modelId.slice(0, 8)}…` : modelId}</span>}
    </span>
  )
}

export function LinkRequest({ requestId }: { requestId: string | null }) {
  if (!requestId) return <span className="text-xs text-muted-foreground">Fuera de un request</span>
  return (
    <Link
      href={`/admin/audit/${requestId}`}
      className="font-mono text-xs text-primary hover:underline"
      title={requestId}
    >
      {requestId.slice(0, 8)}…
    </Link>
  )
}

/** Tabla campo / antes / después de un registro del trail. */
export function TablaCambios({ cambios, className }: { cambios: Cambios; className?: string }) {
  const campos = Object.entries(cambios)
  if (campos.length === 0) return <p className="text-sm text-muted-foreground">Sin campos.</p>
  return (
    <div className={cn("overflow-x-auto rounded-md border", className)}>
      <table className="w-full text-sm">
        <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
          <tr>
            <th className="px-3 py-1.5 font-medium">Campo</th>
            <th className="px-3 py-1.5 font-medium">Antes</th>
            <th className="px-3 py-1.5 font-medium">Después</th>
          </tr>
        </thead>
        <tbody>
          {campos.map(([campo, [antes, despues]]) => (
            <tr key={campo} className="border-t align-top">
              <td className="whitespace-nowrap px-3 py-1.5 font-mono text-xs">{campo}</td>
              <td className="px-3 py-1.5">
                <Valor v={antes} className="bg-red-50 text-red-800" />
              </td>
              <td className="px-3 py-1.5">
                <Valor v={despues} className="bg-emerald-50 text-emerald-800" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Valor({ v, className }: { v: unknown; className: string }) {
  if (v === null || v === undefined) return <span className="text-muted-foreground">—</span>
  return (
    <span
      className={cn(
        "inline-block max-w-md whitespace-pre-wrap break-words rounded px-1.5 py-0.5 font-mono text-xs",
        className,
      )}
    >
      {mostrarValor(v)}
    </span>
  )
}
