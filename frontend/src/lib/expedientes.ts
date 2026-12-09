import { apiDelete, apiGet, apiPatch, apiPost } from "@/lib/api"
import { consultarPuma } from "@/lib/puma"

export interface Expediente {
  id: number
  id_expediente_puma: string
  /** Copia de la carátula de PUMA; null hasta que se consulte el detalle. */
  caratula: string | null
  numero_expediente: string | null
  /** Estado de trámite en PUMA. */
  estado_expediente: string | null
  tipo_proceso: string | null
  /** Usuario del sistema asignado al expediente. */
  id_persona_asignada: number | null
  persona_asignada: { id: number; name: string } | null
  /** Secretaría de PUMA (UUID; la tabla vive en PUMA). */
  id_secretaria: string | null
  fecha_creacion: string
  updated_at: string
}

/** Datos de PUMA que el backend guarda en el expediente (copiados al crear y al ver el detalle). */
export type DatosPumaCopiados = Pick<
  Expediente,
  "caratula" | "numero_expediente" | "estado_expediente" | "tipo_proceso"
>

export interface ExpedienteInput {
  id_expediente_puma: string
  id_persona_asignada?: number | null
  id_secretaria?: string | null
}

/** UUID versión 4 (misma regla que `UUID4` de Pydantic en el backend). */
export const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

export const expedientesApi = {
  listar: (params: { limit: number; offset: number; puma?: string }) => {
    const q = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) })
    if (params.puma) q.set("id_expediente_puma", params.puma)
    return apiGet<Expediente[]>(`/expedientes?${q}`)
  },
  /** Expedientes locales vinculados a alguno de estos IDs de PUMA (una sola consulta). */
  vinculados: (idsPuma: string[]) => {
    const q = new URLSearchParams({ limit: String(idsPuma.length), offset: "0" })
    for (const id of idsPuma) q.append("id_expediente_puma", id)
    return apiGet<Expediente[]>(`/expedientes?${q}`)
  },
  obtener: (id: number) => apiGet<Expediente>(`/expedientes/${id}`),
  crear: (data: ExpedienteInput & Partial<DatosPumaCopiados>) => apiPost<Expediente>("/expedientes", data),
  actualizar: (id: number, data: Partial<ExpedienteInput>) =>
    apiPatch<Expediente>(`/expedientes/${id}`, data),
  borrar: (id: number) => apiDelete(`/expedientes/${id}`),
  detallePuma: (id: number, expand: string[]) => consultarPuma(rutaDetallePuma(id, expand)),
  movimientosPuma: (id: number) => consultarPuma(rutaMovimientosPuma(id)),
}

export function rutaDetallePuma(id: number, expand: string[]): string {
  const q = expand.length ? `?${new URLSearchParams({ expand: expand.join(",") })}` : ""
  return `/expedientes/${id}/puma/detalle${q}`
}

export function rutaMovimientosPuma(id: number): string {
  return `/expedientes/${id}/puma/movimientos`
}
