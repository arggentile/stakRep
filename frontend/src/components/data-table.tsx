"use client"

import { useState } from "react"
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type Column,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table"
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Loader2, Search } from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"

interface DataTableProps<T> {
  columns: ColumnDef<T, any>[] // eslint-disable-line @typescript-eslint/no-explicit-any
  data: T[] | undefined
  /** Primera carga: muestra filas esqueleto. */
  cargando?: boolean
  /** Recargando con datos viejos en pantalla (p. ej. al paginar): muestra el velo "Cargando…". */
  actualizando?: boolean
  /** Placeholder del buscador local. Si se omite, no hay buscador. */
  buscador?: string
  /** Paginación en el cliente (filas por página). Si se omite, se muestran todas. */
  porPagina?: number
  vacio?: React.ReactNode
  className?: string
}

export function DataTable<T>({
  columns,
  data,
  cargando,
  actualizando,
  buscador,
  porPagina,
  vacio = "Sin resultados.",
  className,
}: DataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>([])
  const [filtro, setFiltro] = useState("")

  const table = useReactTable({
    data: data ?? [],
    columns,
    state: { sorting, globalFilter: filtro },
    onSortingChange: setSorting,
    onGlobalFilterChange: setFiltro,
    globalFilterFn: (row, _id, valor: string) =>
      JSON.stringify(row.original).toLowerCase().includes(valor.trim().toLowerCase()),
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    ...(porPagina
      ? {
          getPaginationRowModel: getPaginationRowModel(),
          initialState: { pagination: { pageSize: porPagina } },
        }
      : {}),
  })

  const filas = table.getRowModel().rows
  const totalFiltradas = table.getFilteredRowModel().rows.length

  return (
    <div className={cn("space-y-3", className)}>
      {buscador && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <CampoBusqueda
            value={filtro}
            onChange={(v) => {
              setFiltro(v)
              table.setPageIndex(0)
            }}
            placeholder={buscador}
          />
          {data && (
            <p className="text-sm text-muted-foreground">
              {filtro.trim() ? `${totalFiltradas} de ${data.length}` : data.length} resultados
            </p>
          )}
        </div>
      )}

      <div className="relative overflow-hidden rounded-xl border bg-card shadow-suave">
        <Table>
          <TableHeader className="bg-muted/60">
            {table.getHeaderGroups().map((hg) => (
              <TableRow key={hg.id} className="hover:bg-transparent">
                {hg.headers.map((h) => (
                  <TableHead key={h.id} className="whitespace-nowrap">
                    {h.isPlaceholder ? null : flexRender(h.column.columnDef.header, h.getContext())}
                  </TableHead>
                ))}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody
            className={cn("transition-opacity duration-200", actualizando && "opacity-40")}
          >
            {cargando ? (
              Array.from({ length: 5 }).map((_, i) => (
                <TableRow key={i} className="hover:bg-transparent">
                  {columns.map((_c, j) => (
                    <TableCell key={j}>
                      <Skeleton className="h-4 w-full max-w-40" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : filas.length > 0 ? (
              filas.map((row, i) => (
                <TableRow
                  key={row.id}
                  className="animate-in fade-in-0 fill-mode-both motion-reduce:animate-none"
                  style={{ animationDelay: `${Math.min(i, 15) * 20}ms` }}
                >
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id} className="align-top">
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : (
              <TableRow className="hover:bg-transparent">
                <TableCell
                  colSpan={columns.length}
                  className="h-28 text-center text-muted-foreground"
                >
                  {filtro.trim() ? "Ningún resultado coincide con la búsqueda." : vacio}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
        {actualizando && !cargando && <VeloCargando />}
      </div>

      {porPagina && table.getPageCount() > 1 && (
        <Paginacion
          pagina={table.getState().pagination.pageIndex + 1}
          total={table.getPageCount()}
          hayAnterior={table.getCanPreviousPage()}
          hayMas={table.getCanNextPage()}
          onAnterior={() => table.previousPage()}
          onSiguiente={() => table.nextPage()}
        />
      )}
    </div>
  )
}

/** Input de búsqueda con lupa. Lo usa el buscador local de `DataTable` y las pantallas que
 * buscan en el servidor (con `useDebounced`). */
export function CampoBusqueda({
  value,
  onChange,
  placeholder,
  className,
}: {
  value: string
  onChange: (valor: string) => void
  placeholder?: string
  className?: string
}) {
  return (
    <div className={cn("relative w-full max-w-sm", className)}>
      <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
      <Input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="pl-8"
      />
    </div>
  )
}

/** Página del servidor: total de páginas y si hay siguiente, a partir del total de filas. */
export function paginasDe(pagina: number, total: number | undefined, porPagina: number) {
  const paginas = total ? Math.ceil(total / porPagina) : 0
  return { paginas, hayMas: pagina + 1 < paginas }
}

/** Indicador centrado sobre la tabla mientras llegan los datos nuevos. */
export function VeloCargando({ texto = "Cargando…" }: { texto?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="absolute inset-0 flex items-center justify-center animate-in fade-in-0 duration-200"
    >
      <div className="flex items-center gap-2 rounded-full border bg-card px-4 py-2 text-sm font-medium text-foreground shadow-md">
        <Loader2 className="size-4 animate-spin text-primary" />
        {texto}
      </div>
    </div>
  )
}

/** Encabezado de columna ordenable. */
export function ColumnaOrdenable<T>({ column, titulo }: { column: Column<T>; titulo: string }) {
  const orden = column.getIsSorted()
  const Icono = orden === "asc" ? ArrowUp : orden === "desc" ? ArrowDown : ArrowUpDown
  return (
    <button
      type="button"
      onClick={() => column.toggleSorting(orden === "asc")}
      className="-ml-2 inline-flex items-center gap-1.5 rounded px-2 py-1 hover:bg-accent hover:text-accent-foreground"
    >
      {titulo}
      <Icono className={cn("size-3.5", !orden && "opacity-40")} />
    </button>
  )
}

/**
 * Controles de paginación. Para paginación del servidor pasá `cargando` mientras llega la
 * página nueva: el botón muestra un spinner y se deshabilitan los dos.
 */
export function Paginacion({
  pagina,
  total,
  hayAnterior,
  hayMas,
  cargando,
  onAnterior,
  onSiguiente,
}: {
  pagina: number
  total?: number
  hayAnterior: boolean
  hayMas: boolean
  cargando?: boolean
  onAnterior: () => void
  onSiguiente: () => void
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        {cargando && <Loader2 className="size-4 animate-spin text-primary" />}
        {cargando ? "Cargando página…" : total ? `Página ${pagina} de ${total}` : `Página ${pagina}`}
      </p>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" disabled={!hayAnterior || cargando} onClick={onAnterior}>
          <ChevronLeft />
          Anterior
        </Button>
        <Button variant="outline" size="sm" disabled={!hayMas || cargando} onClick={onSiguiente}>
          Siguiente
          <ChevronRight />
        </Button>
      </div>
    </div>
  )
}
