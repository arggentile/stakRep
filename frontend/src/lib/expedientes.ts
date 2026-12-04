import { API_URL, apiDelete, apiGet, apiGetConHeaders, apiPatch, apiPost } from "@/lib/api"

export interface Expediente {
  id: number
  id_expediente_puma: string
  fecha_creacion: string
  updated_at: string
}

export interface ExpedienteInput {
  id_expediente_puma: string
}

/** UUID versión 4 (misma regla que `UUID4` de Pydantic en el backend). */
export const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

export const expedientesApi = {
  listar: (params: { limit: number; offset: number; puma?: string }) => {
    const q = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) })
    if (params.puma) q.set("id_expediente_puma", params.puma)
    return apiGet<Expediente[]>(`/expedientes?${q}`)
  },
  obtener: (id: number) => apiGet<Expediente>(`/expedientes/${id}`),
  crear: (data: ExpedienteInput) => apiPost<Expediente>("/expedientes", data),
  actualizar: (id: number, data: ExpedienteInput) =>
    apiPatch<Expediente>(`/expedientes/${id}`, data),
  borrar: (id: number) => apiDelete(`/expedientes/${id}`),
  detallePuma: (id: number, expand: string[]) => consultarPuma(rutaDetallePuma(id, expand)),
  movimientosPuma: (id: number) => consultarPuma(rutaMovimientosPuma(id)),
}

/** Resultado de una consulta a PUMA a través del backend. */
export interface ConsultaPuma {
  /** Respuesta de PUMA tal cual (sin schema documentado). */
  datos: unknown
  /** URL del backend que llamó el navegador. */
  urlApi: string
  /** URL que el backend consultó en PUMA (apikey enmascarada). */
  urlPuma: string | null
}

export const HEADER_URL_PUMA = "X-Puma-Url"

export function rutaDetallePuma(id: number, expand: string[]): string {
  const q = expand.length ? `?${new URLSearchParams({ expand: expand.join(",") })}` : ""
  return `/expedientes/${id}/puma/detalle${q}`
}

export function rutaMovimientosPuma(id: number): string {
  return `/expedientes/${id}/puma/movimientos`
}

export function urlApi(ruta: string): string {
  return `${API_URL}${ruta}`
}

async function consultarPuma(ruta: string): Promise<ConsultaPuma> {
  const { data, headers } = await apiGetConHeaders<unknown>(ruta)
  return { datos: data, urlApi: urlApi(ruta), urlPuma: headers.get(HEADER_URL_PUMA) }
}
