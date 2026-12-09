import { apiGet } from "@/lib/api"

/** Usuario para elegir en un selector (el backend solo expone id y nombre). */
export interface UsuarioOpcion {
  id: number
  name: string
}

export const usuariosApi = {
  listar: () => apiGet<UsuarioOpcion[]>("/usuarios"),
}
