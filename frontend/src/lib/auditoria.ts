import { apiGet } from "@/lib/api"

export interface UsuarioResumen {
  id: number
  name: string
  email: string
}

/** Un request que escribió (POST/PUT/PATCH/DELETE) o que llamó a un servicio externo. */
export interface AuditRequest {
  request_id: string
  created_at: string
  user: UsuarioResumen | null
  method: string
  path: string
  route: string | null
  status_code: number
  duration_ms: number
  ip: string | null
  user_agent: string | null
  cambios: number
  acciones: number
  llamadas: number
}

/** `[viejo, nuevo]` por campo. En create viejo es null; en delete, nuevo. "***" = oculto. */
export type Cambios = Record<string, [unknown, unknown]>

export interface AuditCambio {
  id: number
  request_id: string | null
  created_at: string
  user: UsuarioResumen | null
  action: "create" | "update" | "delete"
  model: string
  model_id: string
  changes: Cambios
}

export interface AuditAccion {
  id: number
  request_id: string | null
  created_at: string
  user: UsuarioResumen | null
  action: string
  model: string | null
  model_id: string | null
  data: Record<string, unknown> | null
}

/** Llamado del backend a un servicio externo (PUMA, ONLYOFFICE). Credenciales como "***". */
export interface AuditLlamadaResumen {
  id: number
  request_id: string
  created_at: string
  user: UsuarioResumen | null
  servicio: string
  method: string
  url: string
  /** null: no hubo respuesta (ver `error`). */
  status_code: number | null
  duration_ms: number
  /** Bytes de la respuesta completa. */
  response_size: number | null
  error: string | null
}

export interface AuditLlamada extends AuditLlamadaResumen {
  request_headers: Record<string, string>
  request_body: string | null
  response_headers: Record<string, string> | null
  /** Texto truncado; null si la respuesta era binaria o vacía. */
  response_body: string | null
}

export interface AuditRequestDetalle extends AuditRequest {
  trails: AuditCambio[]
  logs: AuditAccion[]
  curls: AuditLlamada[]
}

type Params = Record<string, string | number | boolean | null | undefined>

function query(params: Params): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "" && v !== false) q.set(k, String(v))
  }
  return q.toString()
}

// `type` y no `interface`: así es asignable a `Params` (index signature).
export type Pagina = {
  limit: number
  offset: number
}

export const auditoriaApi = {
  requests: (f: Pagina & { method?: string; path?: string; solo_errores?: boolean }) =>
    apiGet<AuditRequest[]>(`/auditoria/requests?${query(f)}`),
  request: (requestId: string) =>
    apiGet<AuditRequestDetalle>(`/auditoria/requests/${encodeURIComponent(requestId)}`),
  cambios: (f: Pagina & { model?: string; model_id?: string; action?: string }) =>
    apiGet<AuditCambio[]>(`/auditoria/cambios?${query(f)}`),
  modelos: () => apiGet<string[]>("/auditoria/cambios/modelos"),
  acciones: (f: Pagina & { action?: string }) =>
    apiGet<AuditAccion[]>(`/auditoria/acciones?${query(f)}`),
  llamadas: (f: Pagina & { servicio?: string; url?: string; solo_errores?: boolean }) =>
    apiGet<AuditLlamadaResumen[]>(`/auditoria/llamadas?${query(f)}`),
}

/** Valor de un campo del trail para mostrar en una celda. */
export function mostrarValor(v: unknown): string {
  if (v === null || v === undefined) return "—"
  if (typeof v === "string") return v === "" ? "(vacío)" : v
  return JSON.stringify(v)
}
