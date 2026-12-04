"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useQueryClient } from "@tanstack/react-query"
import { expedientesApi } from "@/lib/expedientes"
import { useRequireAuth } from "@/lib/use-require-auth"
import { ExpedienteForm } from "@/components/expediente-form"

export default function NuevoExpedientePage() {
  useRequireAuth()
  const router = useRouter()
  const qc = useQueryClient()

  return (
    <div className="mx-auto max-w-2xl">
      <Link href="/expedientes" className="text-sm text-brand-600 hover:underline">
        ← Volver
      </Link>
      <h1 className="mt-3 text-2xl font-bold">Nuevo expediente</h1>
      <p className="mt-1 text-sm text-slate-500">
        La fecha de creación se registra automáticamente.
      </p>

      <div className="mt-6">
        <ExpedienteForm
          submitLabel="Crear expediente"
          submittingLabel="Creando…"
          onCancel={() => router.back()}
          onSubmit={async (data) => {
            const exp = await expedientesApi.crear(data)
            qc.invalidateQueries({ queryKey: ["expedientes"] })
            router.push(`/expedientes/${exp.id}`)
          }}
        />
      </div>
    </div>
  )
}
