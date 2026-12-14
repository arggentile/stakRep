import { apiGet, apiGetPagina, apiPostForm } from "@/lib/api"

/**
 * Envíos a PUMA (backend: `routers/envios_puma.py`). Todos quedan en la tabla `envio_puma`,
 * también los que PUMA rechaza: el error trae el id del registro en el header X-Envio-Puma.
 */

export type EstadoEnvio = "pendiente" | "enviado" | "error"

export interface ArchivoEnviado {
  /** "Archivo" (el firmado) o "ArchivosAdjuntos". */
  campo: string
  nombre: string
  tipo: string
  tamanio: number
  sha256: string
}

export interface EnvioPuma {
  id: string
  /** "ingreso-simple", … */
  operacion: string
  estado: EstadoEnvio
  user_id: number | null
  id_expediente: number | null
  id_movimiento: string | null
  id_escrito: number | null
  id_expediente_puma: string | null
  request_id: string | null
  /** URL consultada en PUMA (apikey enmascarada). */
  url: string | null
  /** Body enviado, sin el contenido de los archivos. */
  datos: Record<string, unknown>
  archivos: ArchivoEnviado[] | null
  /** Lo que respondió PUMA. */
  respuesta: unknown
  status_code: number | null
  /** Id de lo que creó PUMA (en ingreso simple, el movimiento). */
  id_puma: string | null
  mensaje: string | null
  created_at: string
  finalizado_at: string | null
}

export const HEADER_ENVIO_PUMA = "X-Envio-Puma"

export const OPERACIONES: Record<string, string> = {
  "ingreso-simple": "Envío simple",
}

export interface IngresoSimpleInput {
  id_expediente: number
  id_movimiento?: string | null
  id_organismo: string
  /** Vacío: la secretaría del expediente. */
  id_organismo_con_acceso?: string | null
  id_tipo_movimiento: string
  descripcion: string
  pronto_despacho: boolean
  /** `id_persona` de PUMA de los firmantes (el primero define el rol). Vacío: el usuario. */
  firmantes: string[]
  /** PDF firmado. Sin archivo: el último PDF firmado del escrito del movimiento. */
  archivoFirmado?: File | null
  /** Adjuntos ya cargados en el expediente o el movimiento. */
  idAdjuntos: number[]
  adjuntosNuevos: File[]
}

export const enviosPumaApi = {
  listar(params: {
    limit: number
    offset: number
    idExpediente?: number
    idMovimiento?: string
    estado?: EstadoEnvio
  }) {
    const q = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) })
    if (params.idExpediente) q.set("id_expediente", String(params.idExpediente))
    if (params.idMovimiento) q.set("id_movimiento", params.idMovimiento)
    if (params.estado) q.set("estado", params.estado)
    return apiGetPagina<EnvioPuma>(`/puma/envios?${q}`)
  },

  obtener: (id: string) => apiGet<EnvioPuma>(`/puma/envios/${id}`),

  ingresoSimple(d: IngresoSimpleInput) {
    const f = new FormData()
    f.append("id_expediente", String(d.id_expediente))
    if (d.id_movimiento) f.append("id_movimiento", d.id_movimiento)
    f.append("id_organismo", d.id_organismo)
    if (d.id_organismo_con_acceso) f.append("id_organismo_con_acceso", d.id_organismo_con_acceso)
    f.append("id_tipo_movimiento", d.id_tipo_movimiento)
    f.append("descripcion", d.descripcion)
    f.append("pronto_despacho", String(d.pronto_despacho))
    d.firmantes.forEach((id) => f.append("id_persona_puma", id))
    if (d.archivoFirmado) f.append("signed_file", d.archivoFirmado)
    d.idAdjuntos.forEach((id) => f.append("id_adjunto", String(id)))
    d.adjuntosNuevos.forEach((a) => f.append("archivos_adjuntos", a))
    return apiPostForm<EnvioPuma>("/puma/envios/ingreso-simple", f)
  },
}

/** Pantalla del envío simple; `movimiento` precarga el envío de ese movimiento. */
export function rutaEnvioSimple(idExpediente: number, idMovimiento?: string): string {
  const q = idMovimiento ? `?${new URLSearchParams({ movimiento: idMovimiento })}` : ""
  return `/expedientes/${idExpediente}/envio-simple${q}`
}
