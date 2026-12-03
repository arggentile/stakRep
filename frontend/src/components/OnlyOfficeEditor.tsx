"use client"

import { useEffect, useRef, useState } from "react"
import { escritosApi, type EditorConfig } from "@/lib/escritos"

declare global {
  interface Window {
    DocsAPI?: {
      DocEditor: new (
        placeholderId: string,
        config: Record<string, unknown>,
      ) => { destroyEditor: () => void }
    }
  }
}

interface Props {
  escritoId: number
  onEstadoChange?: (texto: string, tipo?: "ok" | "error" | "guardando") => void
  onEditorListo?: (listo: boolean) => void
  onCambios?: (sinEnviar: boolean) => void
  onEditorRef?: (editor: { destroyEditor: () => void } | null) => void
}

export function OnlyOfficeEditor({
  escritoId,
  onEstadoChange,
  onEditorListo,
  onCambios,
  onEditorRef,
}: Props) {
  const placeholderRef = useRef<HTMLDivElement>(null)
  const editorRef = useRef<{ destroyEditor: () => void } | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelado = false

    async function iniciar() {
      let cfg: EditorConfig
      try {
        cfg = await escritosApi.editorConfig(escritoId)
      } catch (e) {
        if (!cancelado) setError(e instanceof Error ? e.message : "Error")
        return
      }
      if (cancelado) return

      // Cargar api.js si todavía no está
      await new Promise<void>((resolve, reject) => {
        if (window.DocsAPI) {
          resolve()
          return
        }
        const existing = document.querySelector(`script[src="${cfg.api_js}"]`)
        if (existing) {
          existing.addEventListener("load", () => resolve())
          existing.addEventListener("error", () => reject(new Error("api.js falló")))
          return
        }
        const s = document.createElement("script")
        s.src = cfg.api_js
        s.async = true
        s.onload = () => resolve()
        s.onerror = () => reject(new Error("No se pudo cargar api.js de ONLYOFFICE"))
        document.body.appendChild(s)
      }).catch((e) => {
        if (!cancelado) setError(e.message)
      })
      if (cancelado || !window.DocsAPI) return

      const config = cfg.config as Record<string, unknown>
      config.events = {
        onDocumentReady: () => {
          onEditorListo?.(true)
          onEstadoChange?.("Cambios guardados", "ok")
        },
        onDocumentStateChange: (ev: { data: boolean }) => {
          onCambios?.(ev.data === true)
          onEstadoChange?.(
            ev.data ? "Guardando cambios…" : "Cambios guardados",
            ev.data ? "guardando" : "ok",
          )
        },
        onError: (ev: { data: unknown }) => {
          console.error("ONLYOFFICE", ev.data)
          onEstadoChange?.("Error del editor", "error")
        },
        onRequestRefreshFile: () => {
          window.location.reload()
        },
      }

      const editor = new window.DocsAPI.DocEditor("editor-onlyoffice", config)
      editorRef.current = editor
      onEditorRef?.(editor)
    }

    iniciar()

    return () => {
      cancelado = true
      if (editorRef.current) {
        try {
          editorRef.current.destroyEditor()
        } catch {
          /* ignore */
        }
        editorRef.current = null
        onEditorRef?.(null)
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [escritoId])

  if (error) {
    return (
      <div className="m-4 rounded border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        No se pudo cargar el editor: {error}. Verificá que el servidor de ONLYOFFICE esté corriendo
        y recargá la página.
      </div>
    )
  }

  return <div ref={placeholderRef} id="editor-onlyoffice" className="h-full w-full" />
}
