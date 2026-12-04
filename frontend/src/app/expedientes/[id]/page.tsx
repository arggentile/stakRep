"use client"

import { use, useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { expedientesApi, type Expediente } from "@/lib/expedientes"
import { useRequireAuth } from "@/lib/use-require-auth"
import { formatDateTime } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { MovimientosExpediente } from "@/components/movimientos/movimientos-expediente"

export default function ExpedienteDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  const expedienteId = Number(id)
  const token = useRequireAuth()
  const router = useRouter()
  const qc = useQueryClient()
  const [copiado, setCopiado] = useState(false)

  const { data: exp, isLoading } = useQuery<Expediente>({
    queryKey: ["expediente", expedienteId],
    queryFn: () => expedientesApi.obtener(expedienteId),
    enabled: !!token,
    retry: false,
  })

  const borrar = useMutation({
    mutationFn: () => expedientesApi.borrar(expedienteId),
    onSuccess: () => {
      qc.removeQueries({ queryKey: ["expediente", expedienteId] })
      qc.invalidateQueries({ queryKey: ["expedientes"] })
      router.push("/expedientes")
    },
  })

  if (isLoading || !token) return <p className="text-slate-500">Cargando…</p>
  if (!exp) return <p className="text-slate-500">No encontrado.</p>

  const copiar = async () => {
    await navigator.clipboard.writeText(exp.id_expediente_puma)
    setCopiado(true)
    setTimeout(() => setCopiado(false), 1500)
  }

  return (
    <article className="space-y-6">
      <header>
        <Link href="/expedientes" className="text-sm text-brand-600 hover:underline">
          ← Volver
        </Link>
        <div className="mt-3 flex items-start justify-between gap-4">
          <div>
            <span className="inline-block rounded bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
              Expediente #{exp.id}
            </span>
            <h1 className="mt-2 text-3xl font-bold tracking-tight">Detalle del expediente</h1>
            <p className="mt-2 text-sm text-slate-500">
              Creado el {formatDateTime(exp.fecha_creacion)}
            </p>
          </div>
          <div className="flex shrink-0 gap-2">
            <Link href={`/expedientes/${exp.id}/puma`}>
              <Button size="sm">Ver en PUMA</Button>
            </Link>
            <Link href={`/expedientes/${exp.id}/editar`}>
              <Button variant="secondary" size="sm">
                Editar
              </Button>
            </Link>
            <Button
              variant="danger"
              size="sm"
              onClick={() => {
                if (confirm("¿Borrar este expediente? No se puede deshacer.")) borrar.mutate()
              }}
              disabled={borrar.isPending}
            >
              {borrar.isPending ? "Borrando…" : "Borrar"}
            </Button>
          </div>
        </div>
        {borrar.isError && (
          <div className="mt-3 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {borrar.error instanceof Error ? borrar.error.message : "Error"}
          </div>
        )}
      </header>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-medium text-slate-500">ID de expediente en PUMA</h2>
        <div className="mt-2 flex items-center gap-3">
          <code className="flex-1 break-all rounded-md bg-slate-50 px-3 py-2 font-mono text-base text-slate-900">
            {exp.id_expediente_puma}
          </code>
          <Button variant="ghost" size="sm" onClick={copiar}>
            {copiado ? "¡Copiado!" : "Copiar"}
          </Button>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        <Dato titulo="Fecha de creación" valor={formatDateTime(exp.fecha_creacion)} />
        <Dato titulo="Última modificación" valor={formatDateTime(exp.updated_at)} />
      </section>

      <MovimientosExpediente expedienteId={exp.id} />
    </article>
  )
}

function Dato({ titulo, valor }: { titulo: string; valor: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-sm font-medium text-slate-500">{titulo}</p>
      <p className="mt-1 text-lg font-semibold text-slate-900">{valor}</p>
    </div>
  )
}
