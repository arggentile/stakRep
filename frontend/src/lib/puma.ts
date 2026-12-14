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

/**
 * Organismos habilitados para presentar en un expediente (`organismos-habilitados`). La
 * respuesta es `{success, data: [{id_organismo, descripcion}]}`, completa (sin paginar).
 */
export async function organismosHabilitados(idExpedientePuma: string): Promise<OrganismoPuma[]> {
  const exp = encodeURIComponent(idExpedientePuma)
  const { datos } = await consultarPuma(`/puma/expedientes/${exp}/organismos-habilitados`)
  const sobre = datos as { success?: boolean; message?: string; data?: unknown } | null
  if (sobre?.success === false) throw new Error(sobre.message || "PUMA no devolvió los organismos")
  const data = sobre?.data
  const items = Array.isArray(data) ? data : (data as { items?: unknown } | null)?.items
  return Array.isArray(items)
    ? items.filter(
        (i): i is OrganismoPuma =>
          typeof i?.id_organismo === "string" && typeof i?.descripcion === "string",
      )
    : []
}

/** Empleado de PUMA (posible firmante). `id` es el `id_persona` que se manda a PUMA. */
export interface EmpleadoPuma {
  id: string
  /** "APELLIDO, Nombre". */
  nombre: string
  organismo: string | null
  tipo: string | null
}

/**
 * Busca empleados en `/puma/empleados`: si `texto` son solo dígitos busca por `numero`, si no
 * por `apellido_nombre`. Devuelve los ítems de `data.items` que traen `persona.id_persona`.
 */
export async function buscarEmpleados(texto: string): Promise<EmpleadoPuma[]> {
  const t = texto.trim()
  const q = new URLSearchParams(/^\d+$/.test(t) ? { numero: t } : { apellido_nombre: t })
  const { datos } = await consultarPuma(`/puma/empleados?${q}`)
  const items = (datos as { data?: { items?: unknown } } | null)?.data?.items
  if (!Array.isArray(items)) return []
  const texto_ = (v: unknown) => (typeof v === "string" && v.trim() ? v.trim() : null)
  return items.flatMap((i) => {
    const p = i?.persona
    const id = texto_(p?.id_persona)
    if (!id) return []
    const nombre = [texto_(p?.apellido), texto_(p?.nombre)].filter(Boolean).join(", ")
    return [
      {
        id,
        nombre: nombre || id,
        organismo: texto_(i?.organismo_principal?.organismo?.descripcion),
        tipo: texto_(i?.tipo_empleado?.descripcion),
      },
    ]
  })
}

/** Tipo de movimiento (escrito) que se puede presentar ante un organismo. */
export interface TipoMovimientoPuma {
  id_tipo_movimiento: string
  descripcion: string
}

/**
 * Tipos de movimiento para el envío simple (`tipos-movimientos-by-organismo`). La respuesta no
 * tiene schema documentado: se aceptan los ítems en `data` o en `data.items` (el Yii los
 * mapeaba por `id_tipo_movimiento` → `descripcion`).
 */
export async function tiposMovimiento(
  idExpedientePuma: string,
  idOrganismo: string,
): Promise<TipoMovimientoPuma[]> {
  const q = new URLSearchParams({ id_organismo: idOrganismo })
  const exp = encodeURIComponent(idExpedientePuma)
  const { datos } = await consultarPuma(`/puma/expedientes/${exp}/tipos-movimiento?${q}`)
  const sobre = datos as { success?: boolean; message?: string; data?: unknown } | null
  if (sobre?.success === false) throw new Error(sobre.message || "PUMA no devolvió los tipos")
  const data = sobre?.data
  const items = Array.isArray(data) ? data : (data as { items?: unknown } | null)?.items
  if (!Array.isArray(items)) return []
  return items.flatMap((i) => {
    const id = i?.id_tipo_movimiento
    const descripcion = i?.descripcion
    if ((typeof id !== "string" && typeof id !== "number") || typeof descripcion !== "string")
      return []
    return [{ id_tipo_movimiento: String(id), descripcion }]
  })
}

export const pumaApi = {
  misExpedientes: (f: FiltrosMisExpedientes) => consultarPuma(rutaMisExpedientes(f)),
  archivoMovimiento: (p: ParamsArchivoMovimiento) => consultarPuma(rutaArchivoMovimiento(p)),
  organismos: buscarOrganismos,
  empleados: buscarEmpleados,
}
