/**
 * Cliente de la firma digital de PDFs (backend: `routers/firma.py`). Ver firma.md.
 *
 * El navegador solo arma la carpeta y consulta su estado: la firma la hace el firmador externo
 * con el token de la carpeta, hablando directo con `/sync-firma/*`.
 */
import { API_URL, apiGet, apiGetPagina, apiPost } from "@/lib/api"

export type EstadoCarpeta = "pendiente" | "completada" | "cancelada" | "expirada"
/** Filtro del listado de escritos para firmar (`filtro` de `GET /firma/escritos`). */
export type FiltroFirma = "todos" | "sin-firma" | "firmados" | "en-carpeta"
export type EstadoDocumento = "pendiente" | "firmado" | "error"

export interface EscritoFirma {
  id: number
  referencia: string
  tipo: string
  asunto: string
  destinatario: string
  finalizado_at: string | null
  /** Cantidad de PDFs firmados (cada firma sucesiva suma una). */
  firmas: number
  ultima_firma_at: string | null
  ultima_firma_cn: string | null
  /** Carpeta pendiente que ya contiene al escrito (no se puede volver a enviar). */
  carpeta_pendiente: string | null
}

export interface FirmaEscrito {
  id: number
  escrito_id: number
  carpeta_id: string | null
  sha256: string
  tamanio: number
  certificado_cn: string | null
  certificado_serial: string | null
  certificado_emisor: string | null
  certificado_huella: string | null
  created_at: string
}

export interface DocumentoCarpeta {
  escrito_id: number
  referencia: string
  asunto: string
  estado: EstadoDocumento
  error: string | null
  firmado_at: string | null
}

export interface CarpetaFirma {
  id: string
  estado: EstadoCarpeta
  created_at: string
  expires_at: string
  token_revocado: boolean
  certificado_cn: string | null
  certificado_serial: string | null
  certificado_emisor: string | null
  certificado_huella: string | null
  documentos: DocumentoCarpeta[]
}

export interface TokenFirma {
  token: string
  /** URL del backend que tiene que usar el firmador. */
  api_url: string
  /** Link que abre el firmador (protocolo propio); null si no está configurado. */
  url_firmador: string | null
  /** Contenido del `.cp-sign` que abre el firmador PJRN; null si el backend no lo emite. */
  archivo_firma: string | null
  archivo_nombre: string | null
}

export interface CarpetaCreada extends TokenFirma {
  carpeta: CarpetaFirma
}

function getToken(): string | null {
  if (typeof window === "undefined") return null
  return localStorage.getItem("token")
}

export const firmaApi = {
  /** Escritos finalizados, paginados. `q` busca también por firmante. */
  escritos(params: { limit: number; offset: number; filtro?: FiltroFirma; q?: string }) {
    const p = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) })
    if (params.filtro && params.filtro !== "todos") p.set("filtro", params.filtro)
    if (params.q?.trim()) p.set("q", params.q.trim())
    return apiGetPagina<EscritoFirma>(`/firma/escritos?${p}`)
  },

  firmas: (escritoId: number) => apiGet<FirmaEscrito[]>(`/firma/escritos/${escritoId}/firmas`),

  carpetas: (params: { limit: number; offset: number }) =>
    apiGetPagina<CarpetaFirma>(`/firma/carpetas?limit=${params.limit}&offset=${params.offset}`),

  carpeta: (id: string) => apiGet<CarpetaFirma>(`/firma/carpetas/${id}`),

  crearCarpeta: (escritoIds: number[]) =>
    apiPost<CarpetaCreada>("/firma/carpetas", { escrito_ids: escritoIds }),

  reemitirToken: (id: string) => apiPost<TokenFirma>(`/firma/carpetas/${id}/token`, {}),

  cancelar: (id: string) => apiPost<CarpetaFirma>(`/firma/carpetas/${id}/cancelar`, {}),

  /** Baja el último PDF firmado (o el original sin firmar). fetch + blob: exige el token. */
  async descargarPdf(escritoId: number, original = false) {
    const token = getToken()
    const r = await fetch(
      `${API_URL}/firma/escritos/${escritoId}/pdf${original ? "?original=true" : ""}`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    )
    if (!r.ok) {
      const detalle = await r.json().catch(() => null)
      throw new Error(detalle?.detail ?? `Error ${r.status}`)
    }
    const cd = r.headers.get("Content-Disposition") ?? ""
    const m = cd.match(/filename\*=utf-8''([^;]+)/i) ?? cd.match(/filename="?([^";]+)"?/i)
    const nombre = m ? decodeURIComponent(m[1]) : `escrito-${escritoId}.pdf`

    const url = URL.createObjectURL(await r.blob())
    const a = document.createElement("a")
    a.href = url
    a.download = nombre
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  },
}

/**
 * Baja el `.cp-sign` de la carpeta. El sistema operativo lo abre con "PJRN Firma Digital"
 * (asociación de archivos que registra su instalador), igual que en el sistema anterior.
 */
export function descargarArchivoFirma(t: TokenFirma) {
  if (!t.archivo_firma || !t.archivo_nombre) return
  const url = URL.createObjectURL(new Blob([t.archivo_firma], { type: "application/x-pjrn-sign" }))
  const a = document.createElement("a")
  a.href = url
  a.download = t.archivo_nombre
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const ETIQUETA_CARPETA: Record<EstadoCarpeta, string> = {
  pendiente: "Esperando firma",
  completada: "Completada",
  cancelada: "Cancelada",
  expirada: "Vencida",
}

export const ETIQUETA_DOCUMENTO: Record<EstadoDocumento, string> = {
  pendiente: "Pendiente",
  firmado: "Firmado",
  error: "Error",
}
