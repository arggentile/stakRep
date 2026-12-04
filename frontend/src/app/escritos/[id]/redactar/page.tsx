"use client"

import Link from "next/link"
import { use, useCallback, useRef, useState } from "react"
import { useRouter, useSearchParams } from "next/navigation"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { escritosApi, type EscritoDetail } from "@/lib/escritos"
import { OnlyOfficeEditor } from "@/components/OnlyOfficeEditor"
import { Button } from "@/components/ui/button"

export default function RedactarPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  const escritoId = Number(id)
  const router = useRouter()
  const queryClient = useQueryClient()
  // Pantalla a la que se vuelve al guardar o finalizar (p. ej. el expediente del movimiento).
  // Solo rutas internas: "/algo", nunca "//otro-sitio", "/\otro-sitio" ni una URL absoluta.
  const volverParam = useSearchParams().get("volver")
  const volver = volverParam && /^\/(?![/\\])/.test(volverParam) ? volverParam : null

  const { data: escrito } = useQuery<EscritoDetail>({
    queryKey: ["escrito", escritoId],
    queryFn: () => escritosApi.obtener(escritoId),
  })

  const [estado, setEstado] = useState<{ texto: string; tipo?: string }>({
    texto: "Cargando el editor…",
  })
  const [listo, setListo] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const cambiosRef = useRef(false)
  const editorRef = useRef<{ destroyEditor: () => void } | null>(null)
  const [velo, setVelo] = useState<string | null>(null)
  const [confirmarFinalizar, setConfirmarFinalizar] = useState(false)

  const pausa = (ms: number) => new Promise((r) => setTimeout(r, ms))

  const esperarEnvio = useCallback(async (maxMs: number) => {
    await pausa(400)
    const limite = Date.now() + maxMs
    while (cambiosRef.current && Date.now() < limite) {
      await pausa(150)
    }
  }, [])

  const esperarFinalizacion = useCallback(async () => {
    for (let i = 0; i < 45; i++) {
      await pausa(1000)
      try {
        const r = await escritosApi.estado(escritoId)
        if (r.estado === "finalizado") return
      } catch {
        /* reintenta */
      }
    }
  }, [escritoId])

  const guardar = useCallback(
    async (finalizar: boolean) => {
      if (ocupado) return
      setOcupado(true)
      setVelo(finalizar ? "Finalizando el escrito…" : "Guardando el borrador…")

      try {
        await esperarEnvio(8000)
        const resultado = await escritosApi.guardar(escritoId, finalizar)

        if (editorRef.current) {
          try {
            editorRef.current.destroyEditor()
          } catch {
            /* ignore */
          }
          editorRef.current = null
        }

        if (!resultado.ok && finalizar) {
          setVelo("Esperando la confirmación del guardado…")
          await esperarFinalizacion()
        }
        // El estado/versión del escrito cambió: descartar lo cacheado antes de navegar
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ["escrito", escritoId] }),
          queryClient.invalidateQueries({ queryKey: ["escritos"] }),
          // La tabla de movimientos del expediente muestra el estado del escrito
          queryClient.invalidateQueries({ queryKey: ["movimientos"] }),
        ])
        router.push(volver ?? (finalizar ? `/escritos/${escritoId}` : "/escritos"))
      } catch (e) {
        setOcupado(false)
        setVelo(null)
        setEstado({
          texto: "No se pudo guardar: " + (e instanceof Error ? e.message : "error"),
          tipo: "error",
        })
      }
    },
    [escritoId, esperarEnvio, esperarFinalizacion, ocupado, queryClient, router, volver],
  )

  return (
    <div className="fixed inset-0 flex flex-col bg-slate-50">
      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2">
        <div className="min-w-0 flex gap-2 text-sm">
          <Link href={volver ?? "/escritos"} className="text-brand-600 hover:underline">
            {volver?.startsWith("/expedientes/") ? "Expediente" : "Mis escritos"}
          </Link>
          <span className="text-slate-400">/</span>
          <strong className="truncate">{escrito?.referencia ?? "…"}</strong>
          <span className="truncate text-slate-500">
            {escrito ? ` · ${escrito.tipo}: ${escrito.asunto}` : ""}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={
              "text-xs " +
              (estado.tipo === "error"
                ? "text-red-600"
                : estado.tipo === "guardando"
                ? "text-slate-500"
                : "text-green-600")
            }
          >
            {estado.texto}
          </span>
          <Button
            variant="secondary"
            size="sm"
            disabled={!listo || ocupado}
            onClick={() => guardar(false)}
          >
            Guardar y salir
          </Button>
          <Button
            size="sm"
            disabled={!listo || ocupado}
            onClick={() => setConfirmarFinalizar(true)}
          >
            Finalizar redacción
          </Button>
        </div>
      </div>

      <div className="relative flex-1 overflow-hidden">
        <OnlyOfficeEditor
          escritoId={escritoId}
          onEstadoChange={(texto, tipo) => setEstado({ texto, tipo })}
          onEditorListo={setListo}
          onCambios={(sin) => {
            cambiosRef.current = sin
          }}
          onEditorRef={(ed) => {
            editorRef.current = ed
          }}
        />
        {velo && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-white/80">
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
            <p className="text-sm text-slate-700">{velo}</p>
          </div>
        )}
      </div>

      {confirmarFinalizar && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-semibold">Finalizar redacción</h2>
            <p className="mt-2 text-sm text-slate-600">
              El escrito quedará cerrado y ya no se podrá modificar. A continuación vas a poder
              descargarlo en formato .docx.
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setConfirmarFinalizar(false)}>
                Seguir redactando
              </Button>
              <Button
                onClick={() => {
                  setConfirmarFinalizar(false)
                  guardar(true)
                }}
              >
                Finalizar
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
