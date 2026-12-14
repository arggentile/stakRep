"use client"

import { forwardRef } from "react"
import { useQuery } from "@tanstack/react-query"
import {
  criteriosActuacionApi,
  objetosPronunciamientoApi,
  tematicasApi,
  type CatalogoApi,
  type ItemCatalogo,
} from "@/lib/catalogos"
import { Select } from "@/components/ui/input"

/** Catálogos que usa el movimiento. `queryKey` es la misma que en las pantallas de admin. */
const CATALOGOS = {
  "objetos-pronunciamiento": objetosPronunciamientoApi,
  tematicas: tematicasApi,
  "criterios-actuacion": criteriosActuacionApi,
} satisfies Record<string, CatalogoApi>

export type CatalogoMovimiento = keyof typeof CATALOGOS

/**
 * Selector de un ítem de catálogo. El valor es el id como string ("" = ninguno), así funciona
 * con `register` de react-hook-form.
 */
export const SelectCatalogo = forwardRef<
  HTMLSelectElement,
  React.ComponentProps<typeof Select> & { catalogo: CatalogoMovimiento; textoVacio?: string }
>(({ catalogo, textoVacio = "Sin especificar", disabled, ...props }, ref) => {
  const { data, isLoading, isError } = useQuery<ItemCatalogo[]>({
    queryKey: [catalogo],
    queryFn: () => CATALOGOS[catalogo].listar(),
    staleTime: 5 * 60_000,
  })
  return (
    <Select ref={ref} disabled={disabled || isLoading} {...props}>
      <option value="">
        {isLoading ? "Cargando…" : isError ? "No se pudo cargar" : textoVacio}
      </option>
      {data?.map((item) => (
        <option key={item.id} value={String(item.id)}>
          {item.descripcion}
        </option>
      ))}
    </Select>
  )
})
SelectCatalogo.displayName = "SelectCatalogo"

/** "" → null; "12" → 12. */
export function idDeCatalogo(valor: string): number | null {
  return valor ? Number(valor) : null
}
