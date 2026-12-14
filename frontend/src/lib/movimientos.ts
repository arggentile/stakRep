import { apiDelete, apiGet, apiGetPagina, apiPatch, apiPost, apiPostForm } from "@/lib/api"

/** Ítem de catálogo dentro de un movimiento (temática, criterio, objeto de pronunciamiento). */
export interface CatalogoDeMovimiento {
  id: number
  descripcion: string
}

export interface EstadoMovimiento {
  id: string
  nombre: string
}

export interface EscritoVinculado {
  id: number
  referencia: string
  estado: "borrador" | "finalizado"
  /** null si el escrito es de otro usuario. */
  asunto: string | null
  propio: boolean
}

export interface Movimiento {
  id: string
  id_expediente: number
  id_estado: string
  descripcion: string
  /** Fecha del movimiento, elegida por el usuario (ISO con zona horaria). */
  fecha_creacion: string
  id_escrito: number | null
  /** Copias del tipo y asunto del escrito (null si el movimiento no tiene escrito). */
  tipo_escrito: string | null
  asunto: string | null
  id_destinatario: number | null
  /** Organismo de PUMA y su descripción (copia). */
  id_secretaria: string | null
  secretaria: string | null
  id_objeto_pronunciamiento: number | null
  id_tematica: number | null
  id_criterio_actuacion: number | null
  updated_at: string
  estado: EstadoMovimiento
  escrito: EscritoVinculado | null
  destinatario: { id: number; name: string } | null
  expediente: { id: number; numero_expediente: string | null; caratula: string | null }
  objeto_pronunciamiento: CatalogoDeMovimiento | null
  tematica: CatalogoDeMovimiento | null
  criterio_actuacion: CatalogoDeMovimiento | null
}

export interface MovimientoInput {
  id_expediente: number
  id_estado: string
  descripcion: string
  fecha_creacion: string
  tipo_escrito?: string | null
  asunto?: string | null
  id_destinatario?: number | null
  /** Van juntos: los dos con valor o los dos null. */
  id_secretaria?: string | null
  secretaria?: string | null
  id_objeto_pronunciamiento?: number | null
  id_tematica?: number | null
  id_criterio_actuacion?: number | null
}

/** Datos del escrito nuevo (los mismos que pide "Redactar escrito"). */
export interface EscritoInput {
  tipo: string
  asunto: string
  /** Usuario del sistema; en el documento se escribe su nombre. */
  id_destinatario: number
  archivo?: File
}

function agregarEscrito(form: FormData, e: EscritoInput) {
  form.append("tipo", e.tipo)
  form.append("asunto", e.asunto)
  form.append("id_destinatario", String(e.id_destinatario))
  if (e.archivo) form.append("archivo", e.archivo)
}

export const movimientosApi = {
  estados: () => apiGet<EstadoMovimiento[]>("/estados-movimiento"),

  /** Movimientos de un expediente, paginados en el servidor. */
  listar: (idExpediente: number, params: { limit: number; offset: number }) =>
    apiGetPagina<Movimiento>(
      `/movimientos-expediente?id_expediente=${idExpediente}&limit=${params.limit}&offset=${params.offset}`,
    ),

  /** Todos los movimientos (de cualquier expediente), del más reciente al más viejo. */
  listarTodos(params: { limit: number; offset: number; idEstado?: string }) {
    const q = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) })
    if (params.idEstado) q.set("id_estado", params.idEstado)
    return apiGet<Movimiento[]>(`/movimientos-expediente?${q}`)
  },

  obtener: (id: string) => apiGet<Movimiento>(`/movimientos-expediente/${id}`),

  crear: (data: MovimientoInput) => apiPost<Movimiento>("/movimientos-expediente", data),

  /** Crea el movimiento y un escrito en borrador vinculado, en un solo paso. */
  crearConEscrito(data: MovimientoInput, escrito: EscritoInput) {
    const form = new FormData()
    form.append("id_expediente", String(data.id_expediente))
    form.append("id_estado", data.id_estado)
    form.append("descripcion", data.descripcion)
    form.append("fecha_creacion", data.fecha_creacion)
    if (data.id_secretaria && data.secretaria) {
      form.append("id_secretaria", data.id_secretaria)
      form.append("secretaria", data.secretaria)
    }
    for (const campo of ["id_objeto_pronunciamiento", "id_tematica", "id_criterio_actuacion"] as const) {
      const valor = data[campo]
      if (valor != null) form.append(campo, String(valor))
    }
    agregarEscrito(form, escrito)
    return apiPostForm<Movimiento>("/movimientos-expediente/con-escrito", form)
  },

  /** Crea un escrito para un movimiento que todavía no tiene. */
  agregarEscrito(idMovimiento: string, escrito: EscritoInput) {
    const form = new FormData()
    agregarEscrito(form, escrito)
    return apiPostForm<Movimiento>(`/movimientos-expediente/${idMovimiento}/escrito`, form)
  },

  /** PATCH: solo cambia los campos enviados; null en tipo/asunto/destinatario los borra. */
  actualizar: (id: string, data: Partial<MovimientoInput>) =>
    apiPatch<Movimiento>(`/movimientos-expediente/${id}`, data),

  borrar: (id: string) => apiDelete(`/movimientos-expediente/${id}`),
}

/** Pantalla del editor que, al guardar o finalizar, vuelve a `volver`. */
export function rutaRedactar(idEscrito: number, volver: string): string {
  return `/escritos/${idEscrito}/redactar?${new URLSearchParams({ volver })}`
}
