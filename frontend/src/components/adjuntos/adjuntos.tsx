"use client"

import { useRef } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Download, FileText, Paperclip, Trash2, Upload } from "lucide-react"
import { toast } from "sonner"
import type { Attachment } from "@/lib/api"
import { ACCEPT_ADJUNTOS, adjuntosApi, claveAdjuntos } from "@/lib/adjuntos"
import { formatBytes, formatDateTime } from "@/lib/utils"
import { Button } from "@/components/ui/button"

/**
 * Lista de adjuntos con subida (varios archivos a la vez), descarga y borrado.
 * `base` es la ruta del dueño en la API: `/expedientes/12` o `/movimientos-expediente/<uuid>`.
 */
export function Adjuntos({ base }: { base: string }) {
  const qc = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const clave = claveAdjuntos(base)

  const { data: adjuntos = [], isLoading } = useQuery({
    queryKey: clave,
    queryFn: () => adjuntosApi.listar(base),
  })

  const subir = useMutation({
    mutationFn: async (archivos: File[]) => {
      // De a uno: si uno falla, los anteriores quedan subidos y se informa cuál falló.
      for (const archivo of archivos) {
        try {
          await adjuntosApi.subir(base, archivo)
        } catch (e) {
          throw new Error(`«${archivo.name}»: ${e instanceof Error ? e.message : "error"}`)
        }
      }
      return archivos.length
    },
    onSuccess: (n) => toast.success(n === 1 ? "Adjunto subido" : `${n} adjuntos subidos`),
    onError: (e) => toast.error(`No se pudo subir ${e.message}`),
    onSettled: () => qc.invalidateQueries({ queryKey: clave }),
  })

  const borrar = useMutation({
    mutationFn: (a: Attachment) => adjuntosApi.borrar(base, a.id),
    onSuccess: () => toast.success("Adjunto borrado"),
    onError: (e) => toast.error(e instanceof Error ? e.message : "No se pudo borrar"),
    onSettled: () => qc.invalidateQueries({ queryKey: clave }),
  })

  const elegir = (lista: FileList | null) => {
    const archivos = Array.from(lista ?? [])
    if (archivos.length) subir.mutate(archivos)
    if (input.current) input.current.value = ""
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          {isLoading
            ? "Cargando…"
            : adjuntos.length === 0
              ? "Todavía no hay adjuntos."
              : `${adjuntos.length} ${adjuntos.length === 1 ? "adjunto" : "adjuntos"}`}
        </p>
        <input
          ref={input}
          type="file"
          multiple
          accept={ACCEPT_ADJUNTOS}
          className="hidden"
          onChange={(e) => elegir(e.target.files)}
        />
        <Button
          size="sm"
          variant="secondary"
          disabled={subir.isPending}
          onClick={() => input.current?.click()}
        >
          <Upload />
          {subir.isPending ? "Subiendo…" : "Adjuntar archivos"}
        </Button>
      </div>

      {adjuntos.length > 0 && (
        <ul className="divide-y rounded-md border">
          {adjuntos.map((a) => (
            <li key={a.id} className="flex items-center gap-3 px-3 py-2">
              <FileText className="size-4 shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium" title={a.filename}>
                  {a.filename}
                </p>
                <p className="text-xs text-muted-foreground">
                  {formatBytes(a.size)} · {formatDateTime(a.created_at)}
                </p>
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() =>
                  adjuntosApi
                    .descargar(a)
                    .catch((e) => toast.error(`No se pudo descargar: ${e.message}`))
                }
              >
                <Download />
                Descargar
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="text-destructive hover:text-destructive"
                disabled={borrar.isPending && borrar.variables?.id === a.id}
                onClick={() => {
                  if (confirm(`¿Borrar el adjunto «${a.filename}»? No se puede deshacer.`))
                    borrar.mutate(a)
                }}
              >
                <Trash2 />
                Borrar
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** Sección con título, para la página del expediente. */
export function SeccionAdjuntos({ base, descripcion }: { base: string; descripcion: string }) {
  return (
    <section className="space-y-4">
      <div>
        <h2 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
          <Paperclip className="size-5" />
          Adjuntos
        </h2>
        <p className="text-sm text-muted-foreground">{descripcion}</p>
      </div>
      <div className="rounded-xl border bg-card p-5 shadow-suave">
        <Adjuntos base={base} />
      </div>
    </section>
  )
}
