import { apiGet, apiPost, apiDelete } from "@/lib/api"

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

function getToken(): string | null {
  if (typeof window === "undefined") return null
  return localStorage.getItem("token")
}

export interface TipoEscrito {
  tipo: string
  nombre: string
  descripcion: string
}

export interface Escrito {
  id: number
  referencia: string
  tipo: string
  asunto: string
  destinatario: string
  estado: "borrador" | "finalizado"
  post_id: number | null
  created_at: string
  updated_at: string
  finalizado_at: string | null
}

export interface EscritoDetail extends Escrito {
  doc_key: string
  version: number
  sesion_activa: number
  finalizar_pendiente: number
}

export interface Evento {
  id: number
  momento: string
  origen: string
  status: number | null
  detalle: string
}

export interface EditorConfig {
  api_js: string
  config: Record<string, unknown>
}

export const escritosApi = {
  tipos: () => apiGet<TipoEscrito[]>("/escritos/tipos"),

  listar: (postId?: number) =>
    apiGet<Escrito[]>(postId ? `/escritos?post_id=${postId}` : "/escritos"),

  obtener: (id: number) => apiGet<EscritoDetail>(`/escritos/${id}`),

  eventos: (id: number) => apiGet<Evento[]>(`/escritos/${id}/eventos`),

  editorConfig: (id: number) => apiGet<EditorConfig>(`/escritos/${id}/editor-config`),

  estado: (id: number) =>
    apiGet<{ estado: string; finalizar_pendiente: boolean }>(`/escritos/${id}/estado`),

  async crear(data: {
    tipo: string
    asunto: string
    destinatario: string
    postId?: number
    archivo?: File
  }): Promise<EscritoDetail> {
    const form = new FormData()
    form.append("tipo", data.tipo)
    form.append("asunto", data.asunto)
    form.append("destinatario", data.destinatario)
    if (data.postId != null) form.append("post_id", String(data.postId))
    if (data.archivo) form.append("archivo", data.archivo)

    const token = getToken()
    const r = await fetch(`${API}/escritos`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    })
    if (!r.ok) throw new Error(`Error ${r.status}: ${await r.text()}`)
    return r.json()
  },

  async guardar(id: number, finalizar: boolean) {
    const form = new URLSearchParams({ finalizar: finalizar ? "true" : "false" })
    const token = getToken()
    const r = await fetch(`${API}/escritos/${id}/guardar`, {
      method: "POST",
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: form,
    })
    if (!r.ok) throw new Error(`Error ${r.status}`)
    return r.json() as Promise<{ ok: boolean; finalizado: boolean; detalle: string }>
  },

  /**
   * Descarga el .docx finalizado. Se hace con fetch (y no con un <a href>) porque
   * el backend exige el token en el header Authorization, y un link no lo manda.
   */
  async descargar(id: number) {
    const token = getToken()
    const r = await fetch(`${API}/escritos/${id}/descargar`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!r.ok) {
      const detalle = await r.json().catch(() => null)
      throw new Error(detalle?.detail ?? `Error ${r.status}`)
    }

    // Nombre que manda el backend: filename*=utf-8''ESC-2026-0007%20-%20Asunto.docx
    const cd = r.headers.get("Content-Disposition") ?? ""
    const m = cd.match(/filename\*=utf-8''([^;]+)/i)
    const nombre = m ? decodeURIComponent(m[1]) : `escrito-${id}.docx`

    const url = URL.createObjectURL(await r.blob())
    const a = document.createElement("a")
    a.href = url
    a.download = nombre
    document.body.appendChild(a)
    a.click()
    a.remove()
    // Liberar el blob después de que el navegador arrancó la descarga
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  },

  borrar: (id: number) => apiDelete(`/escritos/${id}`),
}
