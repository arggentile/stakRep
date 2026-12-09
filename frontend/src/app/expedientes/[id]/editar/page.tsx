"use client"

import { use } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { expedientesApi, type Expediente } from "@/lib/expedientes"
import { useRequireAuth } from "@/lib/use-require-auth"
import { ExpedienteForm } from "@/components/expediente-form"

export default function EditarExpedientePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  const expedienteId = Number(id)
  const token = useRequireAuth()
  const router = useRouter()
  const qc = useQueryClient()

  const { data: exp, isLoading } = useQuery<Expediente>({
    queryKey: ["expediente", expedienteId],
    queryFn: () => expedientesApi.obtener(expedienteId),
    enabled: !!token,
    retry: false,
  })

  if (isLoading || !token) return <p className="text-slate-500">Cargando…</p>
  if (!exp) return <p className="text-slate-500">No encontrado.</p>

  return (
    <div>
      <Link href={`/expedientes/${exp.id}`} className="text-sm text-brand-600 hover:underline">
        ← Volver al expediente
      </Link>
      <h1 className="mt-3 text-2xl font-bold">Editar expediente #{exp.id}</h1>

      <div className="mt-6">
        <ExpedienteForm
          defaultValues={{
            id_expediente_puma: exp.id_expediente_puma,
            id_persona_asignada: exp.id_persona_asignada ? String(exp.id_persona_asignada) : "",
          }}
          submitLabel="Guardar cambios"
          submittingLabel="Guardando…"
          onCancel={() => router.back()}
          onSubmit={async (data) => {
            await expedientesApi.actualizar(exp.id, data)
            qc.invalidateQueries({ queryKey: ["expediente", exp.id] })
            qc.invalidateQueries({ queryKey: ["expedientes"] })
            router.push(`/expedientes/${exp.id}`)
          }}
        />
      </div>
    </div>
  )
}
