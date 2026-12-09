"use client"

import { use } from "react"
import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import { ApiError } from "@/lib/api"
import { auditoriaApi, type AuditRequestDetalle } from "@/lib/auditoria"
import { useRequireAuth } from "@/lib/use-require-auth"
import { formatDateTime } from "@/lib/utils"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  AccionTrailBadge,
  MetodoBadge,
  ObjetoCelda,
  StatusBadge,
  TablaCambios,
  UsuarioCelda,
} from "@/components/auditoria/elementos"
import { LlamadaDetalle } from "@/components/auditoria/llamada"

export default function AuditRequestPage({ params }: { params: Promise<{ requestId: string }> }) {
  const { requestId } = use(params)
  const token = useRequireAuth()

  const { data, isLoading, error } = useQuery<AuditRequestDetalle>({
    queryKey: ["auditoria", "request", requestId],
    queryFn: () => auditoriaApi.request(requestId),
    enabled: !!token,
    retry: false,
  })

  const volver = (
    <Link href="/admin/audit" className="text-sm text-primary hover:underline">
      ← Volver a auditoría
    </Link>
  )

  if (isLoading || !token) return <p className="text-muted-foreground">Cargando…</p>
  if (error || !data)
    return (
      <div className="space-y-4">
        {volver}
        <p className="text-muted-foreground">
          {error instanceof ApiError ? error.message : "No se pudo cargar el request."}
        </p>
      </div>
    )

  return (
    <article className="space-y-6">
      <header className="space-y-3">
        {volver}
        <div className="flex flex-wrap items-center gap-3">
          <MetodoBadge method={data.method} />
          <h1 className="font-mono text-2xl font-semibold tracking-tight">{data.path}</h1>
          <StatusBadge status={data.status_code} />
        </div>
        <p className="font-mono text-xs text-muted-foreground">{data.request_id}</p>
      </header>

      <Card>
        <CardContent className="grid gap-x-8 gap-y-4 pt-6 sm:grid-cols-2 lg:grid-cols-3">
          <Dato titulo="Fecha">{formatDateTime(data.created_at)}</Dato>
          <Dato titulo="Usuario">
            <UsuarioCelda user={data.user} />
          </Dato>
          <Dato titulo="Duración">{data.duration_ms} ms</Dato>
          <Dato titulo="Ruta (plantilla)">
            <span className="font-mono text-xs">{data.route ?? "— (no coincidió con ninguna)"}</span>
          </Dato>
          <Dato titulo="IP">
            <span className="font-mono text-xs">{data.ip ?? "—"}</span>
          </Dato>
          <Dato titulo="User-Agent">
            <span className="break-all text-xs">{data.user_agent ?? "—"}</span>
          </Dato>
        </CardContent>
      </Card>

      {data.curls.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Llamados a servicios externos ({data.curls.length})</h2>
          {data.curls.map((c) => (
            <LlamadaDetalle key={c.id} llamada={c} />
          ))}
        </section>
      )}

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Acciones ({data.logs.length})</h2>
        {data.logs.length === 0 ? (
          <p className="text-sm text-muted-foreground">Este request no registró acciones.</p>
        ) : (
          <ul className="space-y-2">
            {data.logs.map((log) => (
              <li key={log.id} className="rounded-lg border bg-card p-3">
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-mono text-sm font-medium">{log.action}</span>
                  <ObjetoCelda model={log.model} modelId={log.model_id} />
                </div>
                {log.data && (
                  <pre className="mt-2 overflow-x-auto rounded bg-muted p-2 text-xs">
                    {JSON.stringify(log.data, null, 2)}
                  </pre>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Cambios en los datos ({data.trails.length})</h2>
        {data.trails.length === 0 ? (
          <p className="text-sm text-muted-foreground">Este request no modificó datos.</p>
        ) : (
          data.trails.map((t) => (
            <Card key={t.id}>
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center gap-3 text-base">
                  <AccionTrailBadge action={t.action} />
                  <ObjetoCelda model={t.model} modelId={t.model_id} />
                </CardTitle>
              </CardHeader>
              <CardContent>
                <TablaCambios cambios={t.changes} />
              </CardContent>
            </Card>
          ))
        )}
      </section>
    </article>
  )
}

function Dato({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{titulo}</p>
      <div className="mt-1 text-sm">{children}</div>
    </div>
  )
}
