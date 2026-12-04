import { apiDelete, apiGet, apiPost, apiPostForm } from "@/lib/api"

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
  updated_at: string
  estado: EstadoMovimiento
  escrito: EscritoVinculado | null
}

export interface MovimientoInput {
  id_expediente: number
  id_estado: string
  descripcion: string
  fecha_creacion: string
}

/** Datos del escrito nuevo (los mismos que pide "Redactar escrito"). */
export interface EscritoInput {
  tipo: string
  asunto: string
  destinatario: string
  archivo?: File
}

function agregarEscrito(form: FormData, e: EscritoInput) {
  form.append("tipo", e.tipo)
  form.append("asunto", e.asunto)
  form.append("destinatario", e.destinatario)
  if (e.archivo) form.append("archivo", e.archivo)
}

export const movimientosApi = {
  estados: () => apiGet<EstadoMovimiento[]>("/estados-movimiento"),

  listar: (idExpediente: number) =>
    apiGet<Movimiento[]>(`/movimientos-expediente?id_expediente=${idExpediente}&limit=200`),

  crear: (data: MovimientoInput) => apiPost<Movimiento>("/movimientos-expediente", data),

  /** Crea el movimiento y un escrito en borrador vinculado, en un solo paso. */
  crearConEscrito(data: MovimientoInput, escrito: EscritoInput) {
    const form = new FormData()
    form.append("id_expediente", String(data.id_expediente))
    form.append("id_estado", data.id_estado)
    form.append("descripcion", data.descripcion)
    form.append("fecha_creacion", data.fecha_creacion)
    agregarEscrito(form, escrito)
    return apiPostForm<Movimiento>("/movimientos-expediente/con-escrito", form)
  },

  /** Crea un escrito para un movimiento que todavía no tiene. */
  agregarEscrito(idMovimiento: string, escrito: EscritoInput) {
    const form = new FormData()
    agregarEscrito(form, escrito)
    return apiPostForm<Movimiento>(`/movimientos-expediente/${idMovimiento}/escrito`, form)
  },

  borrar: (id: string) => apiDelete(`/movimientos-expediente/${id}`),
}

/** Pantalla del editor que, al guardar o finalizar, vuelve a `volver`. */
export function rutaRedactar(idEscrito: number, volver: string): string {
  return `/escritos/${idEscrito}/redactar?${new URLSearchParams({ volver })}`
}
