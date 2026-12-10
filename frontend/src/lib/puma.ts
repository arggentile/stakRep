import { API_URL, apiGetConHeaders } from "@/lib/api"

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

export function urlApi(ruta: string): string {
  return `${API_URL}${ruta}`
}

export async function consultarPuma(ruta: string): Promise<ConsultaPuma> {
  const { data, headers } = await apiGetConHeaders<unknown>(ruta)
  return { datos: data, urlApi: urlApi(ruta), urlPuma: headers.get(HEADER_URL_PUMA) }
}

export interface FiltrosMisExpedientes {
  caratula?: string
  page?: number
  expand?: string[]
}

export function rutaMisExpedientes(f: FiltrosMisExpedientes): string {
  const q = new URLSearchParams()
  if (f.caratula) q.set("caratula", f.caratula)
  if (f.page) q.set("page", String(f.page))
  if (f.expand?.length) q.set("expand", f.expand.join(","))
  const qs = q.toString()
  return `/puma/mis-expedientes${qs ? `?${qs}` : ""}`
}

export interface ParamsArchivoMovimiento {
  idMovimiento: string
  idArchivo: string
  principal: boolean
  idNotificacion?: string | null
}

export function rutaArchivoMovimiento(p: ParamsArchivoMovimiento): string {
  const q = new URLSearchParams({ es_archivo_principal: String(p.principal) })
  if (p.idNotificacion) q.set("id_notificacion", p.idNotificacion)
  const mov = encodeURIComponent(p.idMovimiento)
  const arch = encodeURIComponent(p.idArchivo)
  return `/puma/movimientos/${mov}/archivos/${arch}?${q}`
}

/** URL de la pantalla del front que muestra un archivo (no la del backend). */
export function pantallaArchivo(p: ParamsArchivoMovimiento, expedienteId?: number): string {
  const q = new URLSearchParams()
  if (p.principal) q.set("principal", "1")
  if (p.idNotificacion) q.set("notificacion", p.idNotificacion)
  if (expedienteId) q.set("expediente", String(expedienteId))
  const mov = encodeURIComponent(p.idMovimiento)
  const arch = encodeURIComponent(p.idArchivo)
  const qs = q.toString()
  return `/puma/movimientos/${mov}/archivos/${arch}${qs ? `?${qs}` : ""}`
}

/** Organismo de PUMA (secretaría, juzgado...). La API trae más campos; usamos estos. */
export interface OrganismoPuma {
  id_organismo: string
  descripcion: string
}

/** Busca organismos por descripción. Devuelve los ítems de `data.items`. */
export async function buscarOrganismos(descripcion: string): Promise<OrganismoPuma[]> {
  const q = new URLSearchParams({ descripcion })
  const { datos } = await consultarPuma(`/puma/organismos?${q}`)
  const items = (datos as { data?: { items?: unknown } } | null)?.data?.items
  return Array.isArray(items)
    ? items.filter(
        (i): i is OrganismoPuma =>
          typeof i?.id_organismo === "string" && typeof i?.descripcion === "string",
      )
    : []
}

export const pumaApi = {
  misExpedientes: (f: FiltrosMisExpedientes) => consultarPuma(rutaMisExpedientes(f)),
  archivoMovimiento: (p: ParamsArchivoMovimiento) => consultarPuma(rutaArchivoMovimiento(p)),
  organismos: buscarOrganismos,
}
