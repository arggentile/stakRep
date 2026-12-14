"use client"

import { useEffect, useRef, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Check, ChevronsUpDown, Loader2, X } from "lucide-react"
import { organismosHabilitados, type OrganismoPuma } from "@/lib/puma"
import { cn } from "@/lib/utils"
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command"
import type { OrganismoElegido } from "@/components/puma/select-organismo"

interface Props {
  id?: string
  /** Expediente de PUMA del que se piden los organismos habilitados. */
  idExpedientePuma: string
  value: OrganismoElegido
  onChange: (v: OrganismoElegido) => void
  placeholder?: string
  disabled?: boolean
}

/**
 * Selector de los organismos habilitados para presentar en un expediente (el select2 de
 * organismos del envío simple del Yii). La lista es corta y completa: se pide una vez y se
 * filtra en el navegador. Para buscar entre todos los organismos de PUMA, `SelectOrganismo`.
 */
export function SelectOrganismoHabilitado({
  id,
  idExpedientePuma,
  value,
  onChange,
  placeholder = "Elegí el organismo…",
  disabled,
}: Props) {
  const [abierto, setAbierto] = useState(false)
  const contenedor = useRef<HTMLDivElement>(null)

  const { data, isLoading, isError, error } = useQuery<OrganismoPuma[]>({
    queryKey: ["puma", "organismos-habilitados", idExpedientePuma],
    queryFn: () => organismosHabilitados(idExpedientePuma),
    staleTime: 5 * 60_000,
    retry: false,
  })

  // Cerrar al hacer clic afuera.
  useEffect(() => {
    if (!abierto) return
    const cerrar = (e: MouseEvent) => {
      if (!contenedor.current?.contains(e.target as Node)) setAbierto(false)
    }
    document.addEventListener("mousedown", cerrar)
    return () => document.removeEventListener("mousedown", cerrar)
  }, [abierto])

  const elegir = (o: OrganismoPuma) => {
    onChange({ id: o.id_organismo, descripcion: o.descripcion })
    setAbierto(false)
  }

  const texto = isLoading
    ? "Cargando organismos…"
    : isError
      ? "No se pudieron cargar los organismos"
      : (value?.descripcion ?? (data?.length ? placeholder : "PUMA no devolvió organismos"))

  return (
    <div ref={contenedor} className="relative">
      <div className="flex gap-1">
        <button
          id={id}
          type="button"
          disabled={disabled || isLoading || isError || !data?.length}
          onClick={() => setAbierto((v) => !v)}
          className={cn(
            "flex h-9 w-full items-center justify-between gap-2 rounded-md border border-input bg-background px-3 text-left text-sm shadow-sm",
            "focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50",
            !value && "text-muted-foreground",
          )}
        >
          <span className="truncate">{texto}</span>
          {isLoading ? (
            <Loader2 className="size-4 shrink-0 animate-spin opacity-50" />
          ) : (
            <ChevronsUpDown className="size-4 shrink-0 opacity-50" />
          )}
        </button>
        {value && !disabled && (
          <button
            type="button"
            title="Quitar"
            onClick={() => onChange(null)}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border text-muted-foreground hover:bg-accent"
          >
            <X className="size-4" />
          </button>
        )}
      </div>
      {isError && (
        <p className="mt-1 text-xs text-destructive">
          {error instanceof Error ? error.message : "Error consultando PUMA"}
        </p>
      )}

      {abierto && !!data?.length && (
        <div className="absolute z-50 mt-1 w-full rounded-md border bg-popover shadow-md animate-in fade-in-0">
          <Command>
            <CommandInput
              autoFocus
              placeholder="Filtrar organismos"
              onKeyDown={(e) => e.key === "Escape" && setAbierto(false)}
            />
            <CommandList>
              <CommandEmpty>Sin resultados.</CommandEmpty>
              <CommandGroup>
                {data.map((o) => (
                  <CommandItem
                    key={o.id_organismo}
                    // cmdk filtra por `value`: la descripción (+ id para que sea único).
                    value={`${o.descripcion} ${o.id_organismo}`}
                    onSelect={() => elegir(o)}
                  >
                    <Check
                      className={cn(
                        "size-4",
                        value?.id === o.id_organismo ? "opacity-100" : "opacity-0",
                      )}
                    />
                    {o.descripcion}
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </div>
      )}
    </div>
  )
}
