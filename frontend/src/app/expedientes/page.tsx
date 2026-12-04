"use client"

import Link from "next/link"
import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { expedientesApi, UUID_V4, type Expediente } from "@/lib/expedientes"
import { useRequireAuth } from "@/lib/use-require-auth"
import { formatDateTime } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { FieldError, Input } from "@/components/ui/input"

const PAGE_SIZE = 20

export default function ExpedientesPage() {
  const token = useRequireAuth()
  const [page, setPage] = useState(0)
  const [busqueda, setBusqueda] = useState("")
  const [filtro, setFiltro] = useState<string | null>(null)
  const [errorBusqueda, setErrorBusqueda] = useState<string | null>(null)

  const { data: expedientes, isLoading } = useQuery<Expediente[]>({
    queryKey: ["expedientes", page, filtro],
    queryFn: () =>
      expedientesApi.listar({
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        puma: filtro ?? undefined,
      }),
    enabled: !!token,
  })

  const buscar = (e: React.FormEvent) => {
    e.preventDefault()
    const q = busqueda.trim()
    if (!q) return limpiar()
    if (!UUID_V4.test(q)) {
      setErrorBusqueda("Ingresá un UUID v4 completo")
      return
    }
    setErrorBusqueda(null)
    setPage(0)
    setFiltro(q.toLowerCase())
  }

  const limpiar = () => {
    setBusqueda("")
    setFiltro(null)
    setErrorBusqueda(null)
    setPage(0)
  }

  const hayMas = (expedientes?.length ?? 0) === PAGE_SIZE

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Expedientes</h1>
          <p className="mt-1 text-slate-500">Expedientes vinculados con PUMA.</p>
        </div>
        <div className="flex gap-2">
          <Link href="/puma/mis-expedientes">
            <Button variant="secondary">Mis expedientes en PUMA</Button>
          </Link>
          <Link href="/expedientes/nuevo">
            <Button>Nuevo expediente</Button>
          </Link>
        </div>
      </header>

      <form onSubmit={buscar} className="flex max-w-xl gap-2">
        <div className="flex-1">
          <Input
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar por ID de PUMA…"
            className="font-mono"
            spellCheck={false}
          />
          <FieldError>{errorBusqueda}</FieldError>
        </div>
        <Button type="submit" variant="secondary">
          Buscar
        </Button>
        {filtro && (
          <Button type="button" variant="ghost" onClick={limpiar}>
            Limpiar
          </Button>
        )}
      </form>

      {isLoading || !token ? (
        <p className="text-slate-500">Cargando…</p>
      ) : expedientes && expedientes.length > 0 ? (
        <>
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-slate-600">
                <tr>
                  <th className="px-4 py-2 w-16">#</th>
                  <th className="px-4 py-2">ID PUMA</th>
                  <th className="px-4 py-2">Creado</th>
                  <th className="px-4 py-2">Modificado</th>
                  <th className="px-4 py-2 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {expedientes.map((e) => (
                  <tr key={e.id} className="border-t border-slate-100 hover:bg-slate-50">
                    <td className="px-4 py-2 text-slate-500">{e.id}</td>
                    <td className="px-4 py-2 font-mono text-xs">
                      <Link
                        href={`/expedientes/${e.id}`}
                        className="text-brand-600 hover:underline"
                      >
                        {e.id_expediente_puma}
                      </Link>
                    </td>
                    <td className="px-4 py-2 text-slate-600">{formatDateTime(e.fecha_creacion)}</td>
                    <td className="px-4 py-2 text-slate-600">{formatDateTime(e.updated_at)}</td>
                    <td className="px-4 py-2 text-right">
                      <Link
                        href={`/expedientes/${e.id}/editar`}
                        className="text-sm font-medium text-slate-600 hover:text-brand-600"
                      >
                        Editar
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {(page > 0 || hayMas) && (
            <div className="flex items-center justify-between">
              <Button
                variant="secondary"
                size="sm"
                disabled={page === 0}
                onClick={() => setPage((p) => p - 1)}
              >
                ← Anterior
              </Button>
              <span className="text-sm text-slate-500">Página {page + 1}</span>
              <Button
                variant="secondary"
                size="sm"
                disabled={!hayMas}
                onClick={() => setPage((p) => p + 1)}
              >
                Siguiente →
              </Button>
            </div>
          )}
        </>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center">
          <p className="text-slate-600">
            {filtro ? "No hay ningún expediente con ese ID de PUMA." : "Todavía no hay expedientes."}
          </p>
          {!filtro && (
            <Link
              href="/expedientes/nuevo"
              className="mt-3 inline-block text-sm font-medium text-brand-600 hover:text-brand-700"
            >
              Crear el primero →
            </Link>
          )}
        </div>
      )}
    </div>
  )
}
