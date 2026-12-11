import { apiBlob, apiDelete, apiGet, apiUpload, type Attachment } from "@/lib/api"

/**
 * Adjuntos de un expediente o de un movimiento. `base` es la ruta del dueño:
 * `/expedientes/12` o `/movimientos-expediente/<uuid>`.
 */
export const adjuntosApi = {
  listar: (base: string) => apiGet<Attachment[]>(`${base}/adjuntos`),

  subir: (base: string, archivo: File) => apiUpload<Attachment>(`${base}/adjuntos`, archivo),

  borrar: (base: string, id: number) => apiDelete(`${base}/adjuntos/${id}`),

  /** La descarga pide token: fetch + blob, no `<a href>`. */
  async descargar(adjunto: Attachment) {
    const blob = await apiBlob(`/attachments/${adjunto.id}/download`)
    const url = URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url
    a.download = adjunto.filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  },
}

/** Lo que acepta el backend (TIPOS_PERMITIDOS en app/adjuntos.py), para el selector de archivos. */
export const ACCEPT_ADJUNTOS = [
  ".pdf",
  ".doc",
  ".docx",
  ".odt",
  ".xls",
  ".xlsx",
  ".ods",
  ".zip",
  ".txt",
  ".png",
  ".jpg",
  ".jpeg",
  ".webp",
  ".gif",
].join(",")

export function claveAdjuntos(base: string) {
  return ["adjuntos", base] as const
}
