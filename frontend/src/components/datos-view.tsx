"use client"

import { useMemo } from "react"
import type { ColumnDef } from "@tanstack/react-table"
import { formatDateTime } from "@/lib/utils"
import { ColumnaOrdenable, DataTable } from "@/components/data-table"

/**
 * Muestra de forma legible un JSON sin schema conocido (respuestas de PUMA):
 * objetos como pares clave/valor, listas de objetos planos como tabla y el resto
 * como tarjetas anidadas.
 */
export function DatosView({ valor, nivel = 0 }: { valor: unknown; nivel?: number }) {
  if (Array.isArray(valor)) return <Lista items={valor} nivel={nivel} />
  if (esObjeto(valor)) return <Objeto obj={valor} nivel={nivel} />
  return <Primitivo valor={valor} />
}

type Obj = Record<string, unknown>

function esObjeto(v: unknown): v is Obj {
  return typeof v === "object" && v !== null && !Array.isArray(v)
}

function esPrimitivo(v: unknown): boolean {
  return v === null || (typeof v !== "object" && typeof v !== "function")
}

const ISO_FECHA = /^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?/

export function etiqueta(clave: string): string {
  const t = clave.replace(/_/g, " ").trim()
  return t.charAt(0).toUpperCase() + t.slice(1)
}

function Primitivo({ valor }: { valor: unknown }) {
  if (valor === null || valor === undefined || valor === "")
    return <span className="text-slate-400">—</span>
  if (typeof valor === "boolean") return <span>{valor ? "Sí" : "No"}</span>
  if (typeof valor === "string" && ISO_FECHA.test(valor) && !Number.isNaN(Date.parse(valor)))
    return <span>{valor.length > 10 ? formatDateTime(valor) : valor}</span>
  return <span className="break-words">{String(valor)}</span>
}

function Objeto({ obj, nivel }: { obj: Obj; nivel: number }) {
  const entradas = Object.entries(obj)
  if (entradas.length === 0) return <span className="text-slate-400">—</span>

  const simples = entradas.filter(([, v]) => esPrimitivo(v))
  const compuestas = entradas.filter(([, v]) => !esPrimitivo(v))

  return (
    <div className="space-y-4">
      {simples.length > 0 && (
        <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {simples.map(([k, v]) => (
            <div key={k} className="min-w-0">
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                {etiqueta(k)}
              </dt>
              <dd className="mt-0.5 text-sm text-slate-900">
                <Primitivo valor={v} />
              </dd>
            </div>
          ))}
        </dl>
      )}
      {compuestas.map(([k, v]) => (
        <section
          key={k}
          className={
            nivel === 0
              ? "rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              : "rounded-lg border border-slate-200 bg-slate-50 p-4"
          }
        >
          <h3 className="mb-3 text-sm font-semibold text-slate-700">
            {etiqueta(k)}
            {Array.isArray(v) && (
              <span className="ml-2 font-normal text-slate-400">({v.length})</span>
            )}
          </h3>
          <DatosView valor={v} nivel={nivel + 1} />
        </section>
      ))}
    </div>
  )
}

function Lista({ items, nivel }: { items: unknown[]; nivel: number }) {
  if (items.length === 0) return <p className="text-sm text-slate-400">Sin elementos.</p>

  if (items.every(esPrimitivo))
    return (
      <ul className="flex flex-wrap gap-2">
        {items.map((v, i) => (
          <li key={i} className="rounded bg-slate-100 px-2 py-0.5 text-sm text-slate-700">
            <Primitivo valor={v} />
          </li>
        ))}
      </ul>
    )

  // Lista de objetos planos -> tabla (ordenable y paginada) con la unión de las claves.
  if (items.every((v) => esObjeto(v) && Object.values(v).every(esPrimitivo)))
    return <TablaPlana filas={items as Obj[]} />

  return (
    <ol className="space-y-3">
      {items.map((v, i) => (
        <li key={i} className="rounded-lg border border-slate-200 bg-white p-4">
          <p className="mb-2 text-xs font-medium text-slate-400">#{i + 1}</p>
          <DatosView valor={v} nivel={nivel + 1} />
        </li>
      ))}
    </ol>
  )
}

function TablaPlana({ filas }: { filas: Obj[] }) {
  const columnas = useMemo<ColumnDef<Obj>[]>(
    () =>
      [...new Set(filas.flatMap((f) => Object.keys(f)))].map((c) => ({
        id: c,
        accessorFn: (f: Obj) => {
          const v = f[c]
          return v === null || v === undefined ? "" : typeof v === "boolean" ? String(v) : v
        },
        header: ({ column }) => <ColumnaOrdenable column={column} titulo={etiqueta(c)} />,
        cell: ({ row }) => <Primitivo valor={row.original[c]} />,
      })),
    [filas],
  )
  return <DataTable columns={columnas} data={filas} porPagina={25} />
}

/**
 * Si `datos` es una lista, o un sobre con una única clave que es una lista
 * ({movimientos: [...]}), devuelve esa lista. Si hubiera más campos, extraer la lista
 * los escondería: en ese caso devuelve null.
 */
export function extraerLista(datos: unknown): unknown[] | null {
  if (Array.isArray(datos)) return datos
  if (typeof datos === "object" && datos !== null) {
    const valores = Object.values(datos)
    if (valores.length === 1 && Array.isArray(valores[0])) return valores[0]
  }
  return null
}
