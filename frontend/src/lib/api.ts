import { useAuth } from "@/stores/auth"

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

/** URL base del backend (la que usa el navegador). */
export const API_URL = API

export class ApiError extends Error {
  status: number
  headers?: Headers
  constructor(status: number, message: string, headers?: Headers) {
    super(message)
    this.status = status
    this.headers = headers
  }
}

function getToken(): string | null {
  if (typeof window === "undefined") return null
  return localStorage.getItem("token")
}

/** Sesión vencida o inválida (p. ej. el JWT expiró): se borra el token y se va al login. Si no,
 * el token viejo sigue en localStorage y todas las pantallas fallan con "No autenticado". */
function sesionVencida() {
  if (typeof window === "undefined") return
  useAuth.getState().logout()
  if (window.location.pathname !== "/login") window.location.assign("/login")
}

async function handle(r: Response) {
  if (r.status === 401 && getToken()) sesionVencida()
  if (!r.ok) {
    let msg = `Error ${r.status}`
    try {
      const data = await r.json()
      msg = data.detail ?? JSON.stringify(data)
    } catch {
      /* ignore */
    }
    throw new ApiError(r.status, msg, r.headers)
  }
  if (r.status === 204) return null
  return r.json()
}

function authHeaders(): Record<string, string> {
  const t = getToken()
  return t ? { Authorization: `Bearer ${t}` } : {}
}

export async function apiGet<T>(path: string): Promise<T> {
  const r = await fetch(`${API}${path}`, { headers: authHeaders() })
  return handle(r) as Promise<T>
}

/** Una página de un listado paginado del servidor (`limit`/`offset`). */
export interface Pagina<T> {
  items: T[]
  /** Total de filas con los filtros aplicados (header `X-Total-Count`). */
  total: number
}

/** GET de un listado paginado: el cuerpo son las filas y el total viene en `X-Total-Count`. */
export async function apiGetPagina<T>(path: string): Promise<Pagina<T>> {
  const { data, headers } = await apiGetConHeaders<T[]>(path)
  const total = headers.get("X-Total-Count")
  return { items: data, total: total === null ? data.length : Number(total) }
}

/** Como apiGet, pero devuelve también los headers de la respuesta. */
export async function apiGetConHeaders<T>(path: string): Promise<{ data: T; headers: Headers }> {
  const r = await fetch(`${API}${path}`, { headers: authHeaders() })
  const data = (await handle(r)) as T
  return { data, headers: r.headers }
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${API}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  })
  return handle(r) as Promise<T>
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${API}${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  })
  return handle(r) as Promise<T>
}

/** POST multipart (FormData). El navegador arma el Content-Type con el boundary. */
export async function apiPostForm<T>(path: string, form: FormData): Promise<T> {
  const r = await fetch(`${API}${path}`, { method: "POST", headers: authHeaders(), body: form })
  return handle(r) as Promise<T>
}

export async function apiDelete(path: string): Promise<void> {
  const r = await fetch(`${API}${path}`, {
    method: "DELETE",
    headers: authHeaders(),
  })
  await handle(r)
}

export async function apiUpload<T>(path: string, file: File): Promise<T> {
  const form = new FormData()
  form.append("file", file)
  const r = await fetch(`${API}${path}`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  })
  return handle(r) as Promise<T>
}

/** GET autenticado que devuelve el cuerpo como Blob (descargas). */
export async function apiBlob(path: string): Promise<Blob> {
  const r = await fetch(`${API}${path}`, { headers: authHeaders() })
  if (!r.ok) await handle(r)
  return r.blob()
}

// Tipos
export interface AuthorSummary {
  id: number
  name: string
}

export interface Attachment {
  id: number
  filename: string
  content_type: string
  size: number
  created_at: string
}

export interface User {
  id: number
  email: string
  name: string
  is_admin: boolean
  /** Persona de PUMA propia (null si no tiene): firmante por defecto en los envíos. */
  id_persona_puma: string | null
  created_at: string
}
