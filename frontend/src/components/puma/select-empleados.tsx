"use client"

import { useEffect, useRef, useState } from "react"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { Check, ChevronsUpDown, Loader2, X } from "lucide-react"
import { buscarEmpleados, type EmpleadoPuma } from "@/lib/puma"
import { useDebounced } from "@/lib/use-debounced"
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

/** Empleado elegido: `id` es el `id_persona` de PUMA. */
export type EmpleadoElegido = { id: string; nombre: string }

interface Props {
  id?: string
  value: EmpleadoElegido[]
  onChange: (v: EmpleadoElegido[]) => void
  placeholder?: string
  disabled?: boolean
}

/**
 * Autocompletar múltiple de empleados de PUMA (select2 `multiple`): busca en `/puma/empleados`
 * por apellido y nombre, o por número si se escriben solo dígitos. Los elegidos quedan como
 * chips.
 */
export function SelectEmpleados({
  id,
  value,
  onChange,
  placeholder = "Buscá por apellido y nombre o número…",
  disabled,
}: Props) {
  const [abierto, setAbierto] = useState(false)
  const [texto, setTexto] = useState("")
  const busqueda = useDebounced(texto.trim())
  const contenedor = useRef<HTMLDivElement>(null)

  const esNumero = /^\d+$/.test(busqueda)
  const habilitado = abierto && (esNumero ? busqueda.length > 0 : busqueda.length >= MIN_CARACTERES)
  const { data, isFetching, isError, error } = useQuery<EmpleadoPuma[]>({
    queryKey: ["puma", "empleados", busqueda],
    queryFn: () => buscarEmpleados(busqueda),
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

  const elegido = (idPersona: string) => value.some((v) => v.id === idPersona)
  const alternar = (e: EmpleadoPuma) => {
    onChange(elegido(e.id) ? value.filter((v) => v.id !== e.id) : [...value, { id: e.id, nombre: e.nombre }])
    setTexto("")
  }
  const quitar = (idPersona: string) => onChange(value.filter((v) => v.id !== idPersona))

  let vacio = "Sin resultados."
  if (!habilitado) vacio = `Escribí al menos ${MIN_CARACTERES} letras o el número.`
  else if (isError) vacio = error instanceof Error ? error.message : "No se pudo consultar PUMA."
  else if (isFetching && !data) vacio = "Buscando…"

  return (
    <div ref={contenedor} className="relative">
      <div
        className={cn(
          "flex min-h-9 w-full flex-wrap items-center gap-1 rounded-md border border-input bg-background px-2 py-1 text-sm shadow-sm",
          disabled && "cursor-not-allowed opacity-50",
        )}
      >
        {value.map((v) => (
          <span
            key={v.id}
            className="inline-flex items-center gap-1 rounded bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700 ring-1 ring-inset ring-brand-600/20"
          >
            {v.nombre}
            {!disabled && (
              <button
                type="button"
                title="Quitar"
                onClick={() => quitar(v.id)}
                className="rounded hover:text-destructive"
              >
                <X className="size-3" />
              </button>
            )}
          </span>
        ))}
        <button
          id={id}
          type="button"
          disabled={disabled}
          onClick={() => setAbierto((a) => !a)}
          className="flex h-7 flex-1 items-center justify-between gap-2 px-1 text-left text-muted-foreground focus-visible:outline-none disabled:cursor-not-allowed"
        >
          <span className="truncate">{value.length ? "Agregar firmante…" : placeholder}</span>
          <ChevronsUpDown className="size-4 shrink-0 opacity-50" />
        </button>
      </div>

      {abierto && (
        <div className="absolute z-50 mt-1 w-full rounded-md border bg-popover shadow-md animate-in fade-in-0">
          <Command shouldFilter={false}>
            <div className="relative">
              <CommandInput
                autoFocus
                value={texto}
                onValueChange={setTexto}
                placeholder="Apellido y nombre, o número"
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
                  {data.map((e) => (
                    <CommandItem key={e.id} value={e.id} onSelect={() => alternar(e)}>
                      <Check className={cn("size-4", elegido(e.id) ? "opacity-100" : "opacity-0")} />
                      <div className="min-w-0">
                        <p className="truncate">{e.nombre}</p>
                        {(e.organismo || e.tipo) && (
                          <p className="truncate text-xs text-muted-foreground">
                            {[e.tipo, e.organismo].filter(Boolean).join(" · ")}
                          </p>
                        )}
                      </div>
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
