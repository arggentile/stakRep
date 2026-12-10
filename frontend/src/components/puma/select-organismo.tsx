"use client"

import { useEffect, useRef, useState } from "react"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { Check, ChevronsUpDown, Loader2, X } from "lucide-react"
import { buscarOrganismos, type OrganismoPuma } from "@/lib/puma"
import { cn } from "@/lib/utils"
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command"

const MIN_CARACTERES = 3

/** Valor del selector: el organismo elegido (id + descripción) o null. */
export type OrganismoElegido = { id: string; descripcion: string } | null

interface Props {
  id?: string
  value: OrganismoElegido
  onChange: (v: OrganismoElegido) => void
  placeholder?: string
  disabled?: boolean
}

function useDemorado<T>(valor: T, ms = 300): T {
  const [demorado, setDemorado] = useState(valor)
  useEffect(() => {
    const t = setTimeout(() => setDemorado(valor), ms)
    return () => clearTimeout(t)
  }, [valor, ms])
  return demorado
}

/**
 * Autocompletar de organismos de PUMA (estilo select2): busca en `/puma/organismos`
 * mientras se escribe y devuelve el id y la descripción del elegido.
 */
export function SelectOrganismo({
  id,
  value,
  onChange,
  placeholder = "Buscá una secretaría…",
  disabled,
}: Props) {
  const [abierto, setAbierto] = useState(false)
  const [texto, setTexto] = useState("")
  const busqueda = useDemorado(texto.trim())
  const contenedor = useRef<HTMLDivElement>(null)

  const habilitado = abierto && busqueda.length >= MIN_CARACTERES
  const { data, isFetching, isError, error } = useQuery<OrganismoPuma[]>({
    queryKey: ["puma", "organismos", busqueda],
    queryFn: () => buscarOrganismos(busqueda),
    enabled: habilitado,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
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
    setTexto("")
  }

  let vacio = "Sin resultados."
  if (busqueda.length < MIN_CARACTERES) vacio = `Escribí al menos ${MIN_CARACTERES} letras.`
  else if (isError) vacio = error instanceof Error ? error.message : "No se pudo consultar PUMA."
  else if (isFetching && !data) vacio = "Buscando…"

  return (
    <div ref={contenedor} className="relative">
      <div className="flex gap-1">
        <button
          id={id}
          type="button"
          disabled={disabled}
          onClick={() => setAbierto((v) => !v)}
          className={cn(
            "flex h-9 w-full items-center justify-between gap-2 rounded-md border border-input bg-background px-3 text-left text-sm shadow-sm",
            "focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50",
            !value && "text-muted-foreground",
          )}
        >
          <span className="truncate">{value?.descripcion ?? placeholder}</span>
          <ChevronsUpDown className="size-4 shrink-0 opacity-50" />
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

      {abierto && (
        <div className="absolute z-50 mt-1 w-full rounded-md border bg-popover shadow-md animate-in fade-in-0">
          <Command shouldFilter={false}>
            <div className="relative">
              <CommandInput
                autoFocus
                value={texto}
                onValueChange={setTexto}
                placeholder="Descripción del organismo"
                onKeyDown={(e) => e.key === "Escape" && setAbierto(false)}
              />
              {isFetching && (
                <Loader2 className="absolute right-3 top-3 size-4 animate-spin text-muted-foreground" />
              )}
            </div>
            <CommandList>
              <CommandEmpty>{vacio}</CommandEmpty>
              {habilitado && !isError && !!data?.length && (
                <CommandGroup>
                  {data.map((o) => (
                    <CommandItem
                      key={o.id_organismo}
                      value={o.id_organismo}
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
              )}
            </CommandList>
          </Command>
        </div>
      )}
    </div>
  )
}
