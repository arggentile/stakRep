"use client"

import Link from "next/link"
import { useEffect, useMemo, useState } from "react"
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Download, FileSignature, Loader2, ShieldCheck } from "lucide-react"
import { toast } from "sonner"
import {
  descargarArchivoFirma,
  firmaApi,
  type CarpetaFirma,
  type EscritoFirma,
  type FiltroFirma,
  type TokenFirma,
} from "@/lib/firma"
import { useDebounced } from "@/lib/use-debounced"
import { useRequireAuth } from "@/lib/use-require-auth"
import { formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Label, Select } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  CampoBusqueda,
  ColumnaOrdenable,
  DataTable,
  Paginacion,
  paginasDe,
} from "@/components/data-table"
import { BadgeCarpeta, CarpetaDialog } from "@/components/firma/carpeta-dialog"

// El filtro y la búsqueda los aplica el servidor (`GET /firma/escritos`).
const FILTROS: Record<FiltroFirma, string> = {
  todos: "Todos",
  "sin-firma": "Sin firmar",
  firmados: "Firmados",
  "en-carpeta": "Esperando al firmador",
}

const PAGE_SIZE = 15

const sinDato = <span className="text-muted-foreground">—</span>

function descargar(id: number, original = false) {
  firmaApi
    .descargarPdf(id, original)
    .catch((err: Error) => toast.error(`No se pudo descargar: ${err.message}`))
}

export default function FirmaPage() {
  const token = useRequireAuth()
  const qc = useQueryClient()
  const [filtro, setFiltro] = useState<FiltroFirma>("todos")
  const [busqueda, setBusqueda] = useState("")
  const q = useDebounced(busqueda.trim())
  const [page, setPage] = useState(0)
  const [pageCarpetas, setPageCarpetas] = useState(0)
  const [elegidos, setElegidos] = useState<Set<number>>(new Set())
  const [abierta, setAbierta] = useState<{ id: string; token: TokenFirma | null } | null>(null)

  const escritos = useQuery({
    queryKey: ["firma-escritos", page, filtro, q],
    queryFn: () =>
      firmaApi.escritos({ limit: PAGE_SIZE, offset: page * PAGE_SIZE, filtro, q }),
    enabled: !!token,
    placeholderData: keepPreviousData,
  })
  const carpetas = useQuery({
    queryKey: ["firma-carpetas", pageCarpetas],
    queryFn: () => firmaApi.carpetas({ limit: PAGE_SIZE, offset: pageCarpetas * PAGE_SIZE }),
    enabled: !!token,
    placeholderData: keepPreviousData,
  })
  const pagEscritos = paginasDe(page, escritos.data?.total, PAGE_SIZE)
  const pagCarpetas = paginasDe(pageCarpetas, carpetas.data?.total, PAGE_SIZE)

  // Si la página quedó fuera de rango (p. ej. tras firmar con el filtro "Sin firmar"), volver a la
  // última que existe.
  useEffect(() => {
    const { data, isPlaceholderData } = escritos
    if (data && !isPlaceholderData && page > 0 && page >= pagEscritos.paginas)
      setPage(Math.max(pagEscritos.paginas - 1, 0))
  }, [escritos, page, pagEscritos.paginas])

  const visibles = escritos.data?.items ?? []
  // La selección sobrevive a los cambios de página; "elegir todos" aplica a la página actual.
  // Solo se pueden elegir los que no están ya en una carpeta pendiente.
  const elegibles = visibles.filter((e) => e.carpeta_pendiente == null)
  const todosElegidos = elegibles.length > 0 && elegibles.every((e) => elegidos.has(e.id))

  function alternar(id: number) {
    setElegidos((prev) => {
      const s = new Set(prev)
      if (s.has(id)) s.delete(id)
      else s.add(id)
      return s
    })
  }

  function alternarTodos() {
    setElegidos((prev) => {
      const s = new Set(prev)
      for (const e of elegibles) {
        if (todosElegidos) s.delete(e.id)
        else s.add(e.id)
      }
      return s
    })
  }

  const crear = useMutation({
    mutationFn: () => firmaApi.crearCarpeta([...elegidos]),
    onSuccess: (r) => {
      setElegidos(new Set())
      qc.setQueryData(["firma-carpeta", r.carpeta.id], r.carpeta)
      qc.invalidateQueries({ queryKey: ["firma-escritos"] })
      qc.invalidateQueries({ queryKey: ["firma-carpetas"] })
      const { carpeta, ...token } = r
      setAbierta({ id: carpeta.id, token })
      // Como el sistema anterior: el .cp-sign se baja solo y el SO lo abre con el firmador.
      descargarArchivoFirma(token)
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const columnas = useMemo<ColumnDef<EscritoFirma>[]>(
    () => [
      {
        id: "elegir",
        header: () => (
          <input
            type="checkbox"
            aria-label="Elegir todos"
            checked={todosElegidos}
            disabled={elegibles.length === 0}
            onChange={alternarTodos}
          />
        ),
        cell: ({ row }) => (
          <input
            type="checkbox"
            aria-label={`Elegir ${row.original.referencia}`}
            checked={elegidos.has(row.original.id)}
            disabled={row.original.carpeta_pendiente != null}
            onChange={() => alternar(row.original.id)}
          />
        ),
      },
      {
        accessorKey: "referencia",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Referencia" />,
        cell: ({ row }) => (
          <Link
            href={`/escritos/${row.original.id}`}
            className="font-mono text-xs font-medium text-primary hover:underline"
          >
            {row.original.referencia}
          </Link>
        ),
      },
      {
        accessorKey: "asunto",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Asunto" />,
        cell: ({ row }) => (
          <div>
            <div className="font-medium">{row.original.asunto}</div>
            <div className="text-xs capitalize text-muted-foreground">
              {row.original.tipo} · {row.original.destinatario}
            </div>
          </div>
        ),
      },
      {
        accessorKey: "finalizado_at",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Finalizado" />,
        cell: ({ row }) =>
          row.original.finalizado_at ? (
            <span className="whitespace-nowrap text-muted-foreground">
              {formatDateTime(row.original.finalizado_at)}
            </span>
          ) : (
            sinDato
          ),
      },
      {
        accessorKey: "firmas",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Firma" />,
        cell: ({ row }) => {
          const e = row.original
          if (e.carpeta_pendiente)
            return (
              <button
                type="button"
                onClick={() => setAbierta({ id: e.carpeta_pendiente!, token: null })}
              >
                <Badge variant="info">Esperando al firmador</Badge>
              </button>
            )
          if (e.firmas === 0) return <Badge variant="neutro">Sin firmar</Badge>
          return (
            <div>
              <Badge variant="exito">
                {e.firmas === 1 ? "Firmado" : `${e.firmas} firmas`}
              </Badge>
              {e.ultima_firma_cn && (
                <div className="mt-1 text-xs text-muted-foreground">{e.ultima_firma_cn}</div>
              )}
            </div>
          )
        },
      },
      {
        id: "acciones",
        header: () => <span className="sr-only">Acciones</span>,
        cell: ({ row }) => {
          const e = row.original
          return (
            <div className="text-right">
              {e.firmas > 0 && (
                <Button variant="ghost" size="sm" onClick={() => descargar(e.id)}>
                  <Download />
                  PDF firmado
                </Button>
              )}
            </div>
          )
        },
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [elegidos, todosElegidos, elegibles.length],
  )

  const columnasCarpetas = useMemo<ColumnDef<CarpetaFirma>[]>(
    () => [
      {
        accessorKey: "created_at",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Creada" />,
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-muted-foreground">
            {formatDateTime(row.original.created_at)}
          </span>
        ),
      },
      {
        accessorKey: "estado",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Estado" />,
        cell: ({ row }) => <BadgeCarpeta estado={row.original.estado} />,
      },
      {
        id: "documentos",
        header: "Documentos",
        cell: ({ row }) => {
          const docs = row.original.documentos
          const firmados = docs.filter((d) => d.estado === "firmado").length
          return (
            <div className="max-w-md">
              <div className="text-sm">
                {firmados}/{docs.length} firmados
              </div>
              <div className="truncate text-xs text-muted-foreground">
                {docs.map((d) => d.referencia).join(", ")}
              </div>
            </div>
          )
        },
      },
      {
        accessorKey: "certificado_cn",
        header: "Certificado",
        cell: ({ row }) => row.original.certificado_cn ?? sinDato,
      },
      {
        id: "acciones",
        header: () => <span className="sr-only">Acciones</span>,
        cell: ({ row }) => (
          <div className="text-right">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setAbierta({ id: row.original.id, token: null })}
            >
              Ver
            </Button>
          </div>
        ),
      },
    ],
    [],
  )

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Firma digital</h1>
          <p className="mt-1 text-muted-foreground">
            Elegí escritos finalizados y firmalos en PDF con tu certificado desde el firmador.
          </p>
        </div>
        <Button onClick={() => crear.mutate()} disabled={elegidos.size === 0 || crear.isPending}>
          {crear.isPending ? <Loader2 className="animate-spin" /> : <FileSignature />}
          {crear.isPending
            ? "Generando PDFs…"
            : `Firmar ${elegidos.size || ""} ${elegidos.size === 1 ? "escrito" : "escritos"}`}
        </Button>
      </header>

      <Tabs defaultValue="escritos">
        <TabsList>
          <TabsTrigger value="escritos">Escritos</TabsTrigger>
          <TabsTrigger value="carpetas">Sesiones de firma</TabsTrigger>
        </TabsList>

        <TabsContent value="escritos" className="space-y-3">
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-56">
              <Label htmlFor="filtro-firma">Mostrar</Label>
              <Select
                id="filtro-firma"
                value={filtro}
                onChange={(e) => {
                  setFiltro(e.target.value as FiltroFirma)
                  setPage(0)
                }}
              >
                {Object.entries(FILTROS).map(([clave, titulo]) => (
                  <option key={clave} value={clave}>
                    {titulo}
                  </option>
                ))}
              </Select>
            </div>
            <CampoBusqueda
              value={busqueda}
              onChange={(v) => {
                setBusqueda(v)
                setPage(0)
              }}
              placeholder="Buscar por referencia, asunto, destinatario o firmante…"
            />
            {elegidos.size > 0 && (
              <p className="pb-2 text-sm text-muted-foreground">
                {elegidos.size} elegido{elegidos.size === 1 ? "" : "s"} ·{" "}
                <button
                  type="button"
                  className="text-primary hover:underline"
                  onClick={() => setElegidos(new Set())}
                >
                  limpiar
                </button>
              </p>
            )}
          </div>

          {!escritos.isLoading && escritos.data?.total === 0 && filtro === "todos" && !q ? (
            <div className="rounded-lg border border-dashed p-10 text-center">
              <ShieldCheck className="mx-auto mb-2 size-8 text-muted-foreground" />
              <p className="text-muted-foreground">
                No tenés escritos finalizados. Solo se firman escritos finalizados.
              </p>
              <Button asChild variant="link">
                <Link href="/escritos">Ir a mis escritos →</Link>
              </Button>
            </div>
          ) : (
            <>
              <DataTable
                columns={columnas}
                data={escritos.data?.items}
                cargando={escritos.isLoading}
                actualizando={escritos.isPlaceholderData}
                vacio="Ningún escrito coincide con el filtro."
              />
              {pagEscritos.paginas > 1 && (
                <Paginacion
                  pagina={page + 1}
                  total={pagEscritos.paginas}
                  hayAnterior={page > 0}
                  hayMas={pagEscritos.hayMas}
                  cargando={escritos.isPlaceholderData}
                  onAnterior={() => setPage((p) => p - 1)}
                  onSiguiente={() => setPage((p) => p + 1)}
                />
              )}
            </>
          )}
        </TabsContent>

        <TabsContent value="carpetas" className="space-y-3">
          <DataTable
            columns={columnasCarpetas}
            data={carpetas.data?.items}
            cargando={carpetas.isLoading}
            actualizando={carpetas.isPlaceholderData}
            vacio="Todavía no hubo sesiones de firma."
          />
          {pagCarpetas.paginas > 1 && (
            <Paginacion
              pagina={pageCarpetas + 1}
              total={pagCarpetas.paginas}
              hayAnterior={pageCarpetas > 0}
              hayMas={pagCarpetas.hayMas}
              cargando={carpetas.isPlaceholderData}
              onAnterior={() => setPageCarpetas((p) => p - 1)}
              onSiguiente={() => setPageCarpetas((p) => p + 1)}
            />
          )}
        </TabsContent>
      </Tabs>

      <CarpetaDialog
        carpetaId={abierta?.id ?? null}
        token={abierta?.token ?? null}
        onClose={() => setAbierta(null)}
      />
    </div>
  )
}
