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

async function handle(r: Response) {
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

export function downloadUrl(attachmentId: number): string {
  return `${API}/attachments/${attachmentId}/download`
}

// Tipos
export interface Category {
  id: number
  name: string
  slug: string
}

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

export interface Comment {
  id: number
  body: string
  created_at: string
  author: AuthorSummary
}

export interface PostListItem {
  id: number
  title: string
  created_at: string
  author: AuthorSummary
  category: Category
  comments_count: number
  attachments_count: number
}

export interface PostDetail {
  id: number
  title: string
  content: string
  created_at: string
  updated_at: string
  author: AuthorSummary
  category: Category
  comments: Comment[]
  attachments: Attachment[]
}

export interface User {
  id: number
  email: string
  name: string
  is_admin: boolean
  created_at: string
}
