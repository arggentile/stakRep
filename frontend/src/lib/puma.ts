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

export const pumaApi = {
  misExpedientes: (f: FiltrosMisExpedientes) => consultarPuma(rutaMisExpedientes(f)),
}
