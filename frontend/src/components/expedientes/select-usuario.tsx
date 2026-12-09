"use client"

import { forwardRef } from "react"
import { useQuery } from "@tanstack/react-query"
import { usuariosApi, type UsuarioOpcion } from "@/lib/usuarios"
import { Select } from "@/components/ui/input"

/**
 * Selector de usuario del sistema. El valor es el id como string ("" = sin asignar),
 * así funciona igual con `register` de react-hook-form que controlado.
 */
export const SelectUsuario = forwardRef<
  HTMLSelectElement,
  React.ComponentProps<typeof Select> & { textoVacio?: string }
>(({ textoVacio = "Sin asignar", disabled, ...props }, ref) => {
  const { data: usuarios, isLoading, isError } = useQuery<UsuarioOpcion[]>({
    queryKey: ["usuarios"],
    queryFn: usuariosApi.listar,
    staleTime: 5 * 60_000,
  })
  return (
    <Select ref={ref} disabled={disabled || isLoading} {...props}>
      <option value="">
        {isLoading ? "Cargando usuarios…" : isError ? "No se pudieron cargar" : textoVacio}
      </option>
      {usuarios?.map((u) => (
        <option key={u.id} value={String(u.id)}>
          {u.name}
        </option>
      ))}
    </Select>
  )
})
SelectUsuario.displayName = "SelectUsuario"

/** "" → null; "12" → 12. */
export function usuarioDeSelect(valor: string): number | null {
  return valor ? Number(valor) : null
}
