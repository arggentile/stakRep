"use client"

import { useEffect, useMemo, useState } from "react"
import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Loader2, Pencil, Plus, ShieldAlert, Trash2 } from "lucide-react"
import { toast } from "sonner"
import type { CatalogoApi, ItemCatalogo } from "@/lib/catalogos"
import { useRequireAuth } from "@/lib/use-require-auth"
import { useUsuarioActual } from "@/lib/use-usuario-actual"
import { formatDateTime } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { FieldError, Input, Label } from "@/components/ui/input"
import { ColumnaOrdenable, DataTable } from "@/components/data-table"

const schema = z.object({
  descripcion: z.string().trim().min(1, "Requerido").max(100, "Máximo 100 caracteres"),
})
type Form = z.infer<typeof schema>

interface Props {
  titulo: string
  descripcion: string
  /** Nombre de un ítem en singular, con artículo: "la temática", "el criterio de actuación". */
  singular: { articulo: "el" | "la"; nombre: string }
  queryKey: string
  api: CatalogoApi
  /** Muestra las columnas Creado/Modificado (el catálogo tiene timestamps). */
  conFechas?: boolean
}

/**
 * ABM de un catálogo simple (id + descripción) para administradores: listado con búsqueda,
 * orden y paginación en el cliente, y alta/edición en un diálogo.
 */
export function CatalogoAdmin({ titulo, descripcion, singular, queryKey, api, conFechas }: Props) {
  const token = useRequireAuth()
  const me = useUsuarioActual()
  const esAdmin = !!me.data?.is_admin
  const qc = useQueryClient()
  // undefined: diálogo cerrado; null: alta; ítem: edición.
  const [editando, setEditando] = useState<ItemCatalogo | null | undefined>(undefined)

  const { data, isLoading } = useQuery<ItemCatalogo[]>({
    queryKey: [queryKey],
    queryFn: () => api.listar(),
    enabled: !!token && esAdmin,
  })

  const borrar = useMutation({
    mutationFn: (item: ItemCatalogo) => api.borrar(item.id),
    onSuccess: () => {
      toast.success(`Se borró ${singular.articulo} ${singular.nombre}`)
      return qc.invalidateQueries({ queryKey: [queryKey] })
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "Error"),
  })

  const columnas = useMemo<ColumnDef<ItemCatalogo>[]>(
    () => [
      {
        accessorKey: "id",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="#" />,
        cell: ({ row }) => <span className="text-muted-foreground">{row.original.id}</span>,
      },
      {
        accessorKey: "descripcion",
        header: ({ column }) => <ColumnaOrdenable column={column} titulo="Descripción" />,
        cell: ({ row }) => <span className="font-medium">{row.original.descripcion}</span>,
      },
      ...(conFechas
        ? (["created_at", "updated_at"] as const).map<ColumnDef<ItemCatalogo>>((campo) => ({
            accessorKey: campo,
            header: ({ column }) => (
              <ColumnaOrdenable
                column={column}
                titulo={campo === "created_at" ? "Creado" : "Modificado"}
              />
            ),
            cell: ({ row }) => (
              <span className="text-muted-foreground">
                {row.original[campo] ? formatDateTime(row.original[campo]!) : "—"}
              </span>
            ),
          }))
        : []),
      {
        id: "acciones",
        header: () => <span className="sr-only">Acciones</span>,
        cell: ({ row }) => (
          <div className="flex justify-end gap-1">
            <Button variant="ghost" size="sm" onClick={() => setEditando(row.original)}>
              <Pencil />
              Editar
            </Button>
            <Button
              variant="ghost"
              size="sm"
              className="text-destructive hover:text-destructive"
              disabled={borrar.isPending && borrar.variables?.id === row.original.id}
              onClick={() => {
                if (confirm(`¿Borrar «${row.original.descripcion}»? No se puede deshacer.`))
                  borrar.mutate(row.original)
              }}
            >
              <Trash2 />
              Borrar
            </Button>
          </div>
        ),
      },
    ],
    [conFechas, borrar],
  )

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">{titulo}</h1>
          <p className="mt-1 text-muted-foreground">{descripcion}</p>
        </div>
        {esAdmin && (
          <Button onClick={() => setEditando(null)}>
            <Plus />
            Agregar
          </Button>
        )}
      </header>

      {token && me.data && !esAdmin ? (
        <div className="flex items-center gap-3 rounded-lg border border-dashed p-10 text-muted-foreground">
          <ShieldAlert className="size-5" />
          Solo un administrador puede administrar este catálogo.
        </div>
      ) : !isLoading && data?.length === 0 ? (
        <div className="rounded-lg border border-dashed p-10 text-center">
          <p className="text-muted-foreground">Todavía no hay nada cargado.</p>
          <Button variant="link" onClick={() => setEditando(null)}>
            Cargar {singular.articulo === "la" ? "la primera" : "el primero"} →
          </Button>
        </div>
      ) : (
        <DataTable
          columns={columnas}
          data={data}
          cargando={isLoading || !token || me.isLoading}
          buscador="Buscar por descripción…"
          porPagina={20}
        />
      )}

      <ItemDialog
        item={editando}
        onCerrar={() => setEditando(undefined)}
        singular={singular}
        queryKey={queryKey}
        api={api}
      />
    </div>
  )
}

function ItemDialog({
  item,
  onCerrar,
  singular,
  queryKey,
  api,
}: {
  item: ItemCatalogo | null | undefined
  onCerrar: () => void
  singular: Props["singular"]
  queryKey: string
  api: CatalogoApi
}) {
  const qc = useQueryClient()
  const abierto = item !== undefined
  const [errorServidor, setErrorServidor] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<Form>({ resolver: zodResolver(schema), defaultValues: { descripcion: "" } })

  useEffect(() => {
    if (!abierto) return
    setErrorServidor(null)
    reset({ descripcion: item?.descripcion ?? "" })
  }, [abierto, item, reset])

  const onSubmit = async (v: Form) => {
    setErrorServidor(null)
    try {
      if (item) await api.actualizar(item.id, v.descripcion)
      else await api.crear(v.descripcion)
      await qc.invalidateQueries({ queryKey: [queryKey] })
      toast.success(item ? "Cambios guardados" : `Se agregó ${singular.articulo} ${singular.nombre}`)
      onCerrar()
    } catch (e) {
      setErrorServidor(e instanceof Error ? e.message : "Error")
    }
  }

  return (
    <Dialog open={abierto} onOpenChange={(v) => !v && !isSubmitting && onCerrar()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="first-letter:uppercase">
            {item ? `Editar ${singular.nombre}` : `Nuev${singular.articulo === "la" ? "a" : "o"} ${singular.nombre}`}
          </DialogTitle>
          <DialogDescription>La descripción no puede repetirse.</DialogDescription>
        </DialogHeader>

        <form id="form-catalogo" onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div>
            <Label htmlFor="descripcion">Descripción</Label>
            <Input id="descripcion" autoFocus maxLength={100} {...register("descripcion")} />
            <FieldError>{errors.descripcion?.message}</FieldError>
          </div>
          {errorServidor && (
            <div className="rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
              {errorServidor}
            </div>
          )}
        </form>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={onCerrar} disabled={isSubmitting}>
            Cancelar
          </Button>
          <Button type="submit" form="form-catalogo" disabled={isSubmitting}>
            {isSubmitting && <Loader2 className="animate-spin" />}
            {isSubmitting ? "Guardando…" : "Guardar"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
