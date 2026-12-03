"use client"

import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import { escritosApi, type Escrito } from "@/lib/escritos"
import { formatDate } from "@/lib/utils"
import { Button } from "@/components/ui/button"

export default function EscritosPage() {
  const { data: escritos, isLoading } = useQuery<Escrito[]>({
    queryKey: ["escritos"],
    queryFn: () => escritosApi.listar(),
  })

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Mis escritos</h1>
          <p className="mt-1 text-slate-500">Documentos .docx editables con ONLYOFFICE.</p>
        </div>
        <Link href="/escritos/nuevo">
          <Button>Redactar escrito</Button>
        </Link>
      </header>

      {isLoading ? (
        <p className="text-slate-500">Cargando…</p>
      ) : escritos && escritos.length > 0 ? (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-4 py-2">Referencia</th>
                <th className="px-4 py-2">Asunto</th>
                <th className="px-4 py-2">Tipo</th>
                <th className="px-4 py-2">Estado</th>
                <th className="px-4 py-2">Modificado</th>
                <th className="px-4 py-2 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {escritos.map((e) => (
                <tr key={e.id} className="border-t border-slate-100 hover:bg-slate-50">
                  <td className="px-4 py-2 font-mono text-xs text-slate-700">
                    <Link href={`/escritos/${e.id}`} className="text-brand-600 hover:underline">
                      {e.referencia}
                    </Link>
                  </td>
                  <td className="px-4 py-2">{e.asunto}</td>
                  <td className="px-4 py-2 capitalize text-slate-600">{e.tipo}</td>
                  <td className="px-4 py-2">
                    {e.estado === "finalizado" ? (
                      <span className="rounded bg-green-100 px-2 py-0.5 text-xs font-medium text-green-700">
                        Finalizado
                      </span>
                    ) : (
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                        Borrador
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2 text-xs text-slate-500">{formatDate(e.updated_at)}</td>
                  <td className="px-4 py-2 text-right">
                    {e.estado === "finalizado" ? (
                      <button
                        type="button"
                        onClick={() =>
                          escritosApi
                            .descargar(e.id)
                            .catch((err) => alert(`No se pudo descargar: ${err.message}`))
                        }
                        className="text-sm text-brand-600 hover:underline"
                      >
                        Descargar .docx
                      </button>
                    ) : (
                      <Link
                        href={`/escritos/${e.id}/redactar`}
                        className="text-sm text-brand-600 hover:underline"
                      >
                        Continuar
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center">
          <p className="text-slate-600">Todavía no hay escritos.</p>
          <Link
            href="/escritos/nuevo"
            className="mt-3 inline-block text-sm font-medium text-brand-600 hover:underline"
          >
            Redactar el primero →
          </Link>
        </div>
      )}
    </div>
  )
}
