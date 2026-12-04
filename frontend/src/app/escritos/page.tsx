"use client"

import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Download, PenLine, Plus } from "lucide-react"
import { toast } from "sonner"
import { escritosApi, type Escrito } from "@/lib/escritos"
import { formatDate } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { ColumnaOrdenable, DataTable } from "@/components/data-table"

const columnas: ColumnDef<Escrito>[] = [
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
    cell: ({ row }) => <span className="font-medium">{row.original.asunto}</span>,
  },
  {
    accessorKey: "tipo",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Tipo" />,
    cell: ({ row }) => <span className="capitalize text-muted-foreground">{row.original.tipo}</span>,
  },
  {
    accessorKey: "estado",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Estado" />,
    cell: ({ row }) =>
      row.original.estado === "finalizado" ? (
        <Badge variant="exito">Finalizado</Badge>
      ) : (
        <Badge variant="advertencia">Borrador</Badge>
      ),
  },
  {
    accessorKey: "updated_at",
    header: ({ column }) => <ColumnaOrdenable column={column} titulo="Modificado" />,
    cell: ({ row }) => (
      <span className="text-muted-foreground">{formatDate(row.original.updated_at)}</span>
    ),
  },
  {
    id: "acciones",
    header: () => <span className="sr-only">Acciones</span>,
    cell: ({ row }) => {
      const e = row.original
      return (
        <div className="text-right">
          {e.estado === "finalizado" ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={() =>
                escritosApi
                  .descargar(e.id)
                  .catch((err) => toast.error(`No se pudo descargar: ${err.message}`))
              }
            >
              <Download />
              Descargar .docx
            </Button>
          ) : (
            <Button asChild variant="ghost" size="sm">
              <Link href={`/escritos/${e.id}/redactar`}>
                <PenLine />
                Continuar
              </Link>
            </Button>
          )}
        </div>
      )
    },
  },
]

export default function EscritosPage() {
  const { data: escritos, isLoading } = useQuery<Escrito[]>({
    queryKey: ["escritos"],
    queryFn: () => escritosApi.listar(),
  })

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Mis escritos</h1>
          <p className="mt-1 text-muted-foreground">Documentos .docx editables con ONLYOFFICE.</p>
        </div>
        <Button asChild>
          <Link href="/escritos/nuevo">
            <Plus />
            Redactar escrito
          </Link>
        </Button>
      </header>

      {!isLoading && escritos?.length === 0 ? (
        <div className="rounded-lg border border-dashed p-10 text-center">
          <p className="text-muted-foreground">Todavía no hay escritos.</p>
          <Button asChild variant="link">
            <Link href="/escritos/nuevo">Redactar el primero →</Link>
          </Button>
        </div>
      ) : (
        <DataTable
          columns={columnas}
          data={escritos}
          cargando={isLoading}
          buscador="Buscar por referencia, asunto o tipo…"
          porPagina={15}
        />
      )}
    </div>
  )
}
