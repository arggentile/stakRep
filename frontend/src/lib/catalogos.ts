import { apiDelete, apiGet, apiPatch, apiPost } from "@/lib/api"

/** Ítem de un catálogo simple (temáticas, criterios de actuación, objetos de pronunciamiento): id + descripción. */
export interface ItemCatalogo {
  id: number
  descripcion: string
  /** Solo los catálogos con timestamps (criterios de actuación, objetos de pronunciamiento). */
  created_at?: string
  updated_at?: string
}

export type Tematica = ItemCatalogo
export type CriterioActuacion = ItemCatalogo & { created_at: string; updated_at: string }
export type ObjetoPronunciamiento = ItemCatalogo & { created_at: string; updated_at: string }

/** Tope de `limit` que acepta la API en los catálogos. */
const POR_PEDIDO = 200

export interface CatalogoApi {
  /** Trae el catálogo completo (pide de a 200 hasta que no haya más). */
  listar: () => Promise<ItemCatalogo[]>
  crear: (descripcion: string) => Promise<ItemCatalogo>
  actualizar: (id: number, descripcion: string) => Promise<ItemCatalogo>
  borrar: (id: number) => Promise<void>
}

function catalogoApi(ruta: string): CatalogoApi {
  return {
    async listar() {
      const todos: ItemCatalogo[] = []
      for (let offset = 0; ; offset += POR_PEDIDO) {
        const pagina = await apiGet<ItemCatalogo[]>(`${ruta}?limit=${POR_PEDIDO}&offset=${offset}`)
        todos.push(...pagina)
        if (pagina.length < POR_PEDIDO) return todos
      }
    },
    crear: (descripcion) => apiPost<ItemCatalogo>(ruta, { descripcion }),
    actualizar: (id, descripcion) => apiPatch<ItemCatalogo>(`${ruta}/${id}`, { descripcion }),
    borrar: (id) => apiDelete(`${ruta}/${id}`),
  }
}

export const tematicasApi = catalogoApi("/tematicas")
export const criteriosActuacionApi = catalogoApi("/criterios-actuacion")
export const objetosPronunciamientoApi = catalogoApi("/objetos-pronunciamiento")
