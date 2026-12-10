"use client"

import Link from "next/link"
import { useMemo, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Download, FileSignature, Loader2, ShieldCheck } from "lucide-react"
import { toast } from "sonner"
import {
  descargarArchivoFirma,
  firmaApi,
  type CarpetaFirma,
  type EscritoFirma,
  type TokenFirma,
} from "@/lib/firma"
import { useRequireAuth } from "@/lib/use-require-auth"
import { formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Label, Select } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ColumnaOrdenable, DataTable } from "@/components/data-table"
import { BadgeCarpeta, CarpetaDialog } from "@/components/firma/carpeta-dialog"

type Filtro = "todos" | "sin-firma" | "firmados" | "en-carpeta"

const FILTROS: Record<Filtro, { titulo: string; pasa: (e: EscritoFirma) => boolean }> = {
  todos: { titulo: "Todos", pasa: () => true },
  "sin-firma": { titulo: "Sin firmar", pasa: (e) => e.firmas === 0 },
  firmados: { titulo: "Firmados", pasa: (e) => e.firmas > 0 },
  "en-carpeta": { titulo: "Esperando al firmador", pasa: (e) => e.carpeta_pendiente != null },
}

const sinDato = <span className="text-muted-foreground">—</span>

function descargar(id: number, original = false) {
  firmaApi
    .descargarPdf(id, original)
    .catch((err: Error) => toast.error(`No se pudo descargar: ${err.message}`))
}

export default function FirmaPage() {
  const token = useRequireAuth()
  const qc = useQueryClient()
  const [filtro, setFiltro] = useState<Filtro>("todos")
  const [elegidos, setElegidos] = useState<Set<number>>(new Set())
  const [abierta, setAbierta] = useState<{ id: string; token: TokenFirma | null } | null>(null)

  const { data: escritos, isLoading } = useQuery({
    queryKey: ["firma-escritos"],
    queryFn: firmaApi.escritos,
    enabled: !!token,
  })
  const { data: carpetas, isLoading: cargandoCarpetas } = useQuery({
    queryKey: ["firma-carpetas"],
    queryFn: firmaApi.carpetas,
    enabled: !!token,
  })

  const visibles = useMemo(
    () => (escritos ?? []).filter(FILTROS[filtro].pasa),
    [escritos, filtro],
  )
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
                onChange={(e) => setFiltro(e.target.value as Filtro)}
              >
                {Object.entries(FILTROS).map(([clave, f]) => (
                  <option key={clave} value={clave}>
                    {f.titulo}
                  </option>
                ))}
              </Select>
            </div>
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

          {!isLoading && escritos?.length === 0 ? (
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
            <DataTable
              columns={columnas}
              data={visibles}
              cargando={isLoading}
              buscador="Buscar por referencia, asunto, destinatario o firmante…"
              porPagina={15}
              vacio="Ningún escrito coincide con el filtro."
            />
          )}
        </TabsContent>

        <TabsContent value="carpetas">
          <DataTable
            columns={columnasCarpetas}
            data={carpetas}
            cargando={cargandoCarpetas}
            porPagina={15}
            vacio="Todavía no hubo sesiones de firma."
          />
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
