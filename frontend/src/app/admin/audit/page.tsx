"use client"

import Link from "next/link"
import { useState } from "react"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { ShieldAlert } from "lucide-react"
import {
  auditoriaApi,
  type AuditAccion,
  type AuditCambio,
  type AuditLlamadaResumen,
  type AuditRequest,
} from "@/lib/auditoria"
import { useRequireAuth } from "@/lib/use-require-auth"
import { useUsuarioActual } from "@/lib/use-usuario-actual"
import { formatBytes, formatDateTime } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Input, Label, Select } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { DataTable, Paginacion } from "@/components/data-table"
import {
  AccionTrailBadge,
  LinkRequest,
  MetodoBadge,
  ObjetoCelda,
  StatusBadge,
  TablaCambios,
  UsuarioCelda,
} from "@/components/auditoria/elementos"
import { ServicioBadge, StatusLlamada } from "@/components/auditoria/llamada"

const PAGE_SIZE = 25

export default function AuditoriaPage() {
  const token = useRequireAuth()
  const me = useUsuarioActual()
  const esAdmin = !!me.data?.is_admin

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-bold tracking-tight">Auditoría</h1>
        <p className="mt-1 text-muted-foreground">
          Requests que escribieron, cambios en los datos, acciones de negocio y llamados a
          servicios externos.
        </p>
      </header>

      {token && me.data && !esAdmin ? (
        <div className="flex items-center gap-3 rounded-lg border border-dashed p-10 text-muted-foreground">
          <ShieldAlert className="size-5" />
          Solo un administrador puede ver la auditoría.
        </div>
      ) : (
        <Tabs defaultValue="requests">
          <TabsList>
            <TabsTrigger value="requests">Requests</TabsTrigger>
            <TabsTrigger value="cambios">Cambios</TabsTrigger>
            <TabsTrigger value="acciones">Acciones</TabsTrigger>
            <TabsTrigger value="llamadas">Llamados externos</TabsTrigger>
          </TabsList>
          <TabsContent value="requests" className="mt-4">
            <VistaRequests habilitado={esAdmin} />
          </TabsContent>
          <TabsContent value="cambios" className="mt-4">
            <VistaCambios habilitado={esAdmin} />
          </TabsContent>
          <TabsContent value="acciones" className="mt-4">
            <VistaAcciones habilitado={esAdmin} />
          </TabsContent>
          <TabsContent value="llamadas" className="mt-4">
            <VistaLlamadas habilitado={esAdmin} />
          </TabsContent>
        </Tabs>
      )}
    </div>
  )
}

/** Paginación del servidor: hay más si la página vino llena. */
function PaginacionServidor({
  page,
  setPage,
  cantidad,
  cargando,
}: {
  page: number
  setPage: (f: (p: number) => number) => void
  cantidad: number
  cargando: boolean
}) {
  const hayMas = cantidad === PAGE_SIZE
  if (page === 0 && !hayMas) return null
  return (
    <Paginacion
      pagina={page + 1}
      hayAnterior={page > 0}
      hayMas={hayMas}
      cargando={cargando}
      onAnterior={() => setPage((p) => p - 1)}
      onSiguiente={() => setPage((p) => p + 1)}
    />
  )
}

function Fecha({ iso, href }: { iso: string; href?: string }) {
  const texto = <span className="whitespace-nowrap">{formatDateTime(iso)}</span>
  return href ? (
    <Link href={href} className="text-primary hover:underline">
      {texto}
    </Link>
  ) : (
    <span className="text-muted-foreground">{texto}</span>
  )
}

// ---------- Requests ----------

const columnasRequests: ColumnDef<AuditRequest>[] = [
  {
    accessorKey: "created_at",
    header: "Fecha",
    cell: ({ row }) => (
      <Fecha iso={row.original.created_at} href={`/admin/audit/${row.original.request_id}`} />
    ),
  },
  { id: "usuario", header: "Usuario", cell: ({ row }) => <UsuarioCelda user={row.original.user} /> },
  { accessorKey: "method", header: "Método", cell: ({ row }) => <MetodoBadge method={row.original.method} /> },
  {
    accessorKey: "path",
    header: "Ruta",
    cell: ({ row }) => (
      <div className="max-w-sm">
        <p className="truncate font-mono text-xs">{row.original.path}</p>
        {row.original.route && row.original.route !== row.original.path && (
          <p className="truncate font-mono text-xs text-muted-foreground">{row.original.route}</p>
        )}
      </div>
    ),
  },
  {
    accessorKey: "status_code",
    header: "Status",
    cell: ({ row }) => <StatusBadge status={row.original.status_code} />,
  },
  {
    accessorKey: "duration_ms",
    header: "Duración",
    cell: ({ row }) => (
      <span className="whitespace-nowrap tabular-nums text-muted-foreground">
        {row.original.duration_ms} ms
      </span>
    ),
  },
  {
    id: "efectos",
    header: "Efectos",
    cell: ({ row }) => {
      const { cambios, acciones, llamadas } = row.original
      const partes = [
        cambios > 0 && `${cambios} ${cambios === 1 ? "cambio" : "cambios"}`,
        acciones > 0 && `${acciones} ${acciones === 1 ? "acción" : "acciones"}`,
        llamadas > 0 && `${llamadas} ${llamadas === 1 ? "llamado" : "llamados"}`,
      ].filter(Boolean)
      if (partes.length === 0) return <span className="text-muted-foreground">—</span>
      return <span className="whitespace-nowrap text-sm">{partes.join(" · ")}</span>
    },
  },
]

function VistaRequests({ habilitado }: { habilitado: boolean }) {
  const [page, setPage] = useState(0)
  const [method, setMethod] = useState("")
  const [soloErrores, setSoloErrores] = useState(false)
  const [ruta, setRuta] = useState("")
  const [path, setPath] = useState("")

  const filtros = { method, path, solo_errores: soloErrores }
  const consulta = useQuery<AuditRequest[]>({
    queryKey: ["auditoria", "requests", filtros, page],
    queryFn: () =>
      auditoriaApi.requests({ ...filtros, limit: PAGE_SIZE, offset: page * PAGE_SIZE }),
    enabled: habilitado,
    placeholderData: keepPreviousData,
  })

  const buscar = (e: React.FormEvent) => {
    e.preventDefault()
    setPath(ruta.trim())
    setPage(0)
  }

  return (
    <div className="space-y-4">
      <form onSubmit={buscar} className="flex flex-wrap items-end gap-3">
        <div className="w-40">
          <Label htmlFor="f-metodo">Método</Label>
          <Select
            id="f-metodo"
            value={method}
            onChange={(e) => {
              setMethod(e.target.value)
              setPage(0)
            }}
          >
            <option value="">Todos</option>
            {["GET", "POST", "PUT", "PATCH", "DELETE"].map((m) => (
              <option key={m}>{m}</option>
            ))}
          </Select>
        </div>
        <div className="w-72">
          <Label htmlFor="f-ruta">Ruta</Label>
          <Input
            id="f-ruta"
            value={ruta}
            onChange={(e) => setRuta(e.target.value)}
            placeholder="/escritos…"
            className="font-mono"
          />
        </div>
        <Button type="submit" variant="secondary">
          Buscar
        </Button>
        <label className="flex h-9 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={soloErrores}
            onChange={(e) => {
              setSoloErrores(e.target.checked)
              setPage(0)
            }}
            className="size-4 accent-primary"
          />
          Solo errores (status ≥ 400)
        </label>
      </form>
      <DataTable
        columns={columnasRequests}
        data={consulta.data}
        cargando={consulta.isLoading || !habilitado}
        actualizando={consulta.isPlaceholderData}
        vacio="No hay requests registrados con esos filtros."
      />
      <PaginacionServidor
        page={page}
        setPage={setPage}
        cantidad={consulta.data?.length ?? 0}
        cargando={consulta.isPlaceholderData}
      />
    </div>
  )
}

// ---------- Cambios (trail) ----------

const columnasCambios: ColumnDef<AuditCambio>[] = [
  { accessorKey: "created_at", header: "Fecha", cell: ({ row }) => <Fecha iso={row.original.created_at} /> },
  { id: "usuario", header: "Usuario", cell: ({ row }) => <UsuarioCelda user={row.original.user} /> },
  { accessorKey: "action", header: "Tipo", cell: ({ row }) => <AccionTrailBadge action={row.original.action} /> },
  {
    id: "objeto",
    header: "Objeto",
    cell: ({ row }) => <ObjetoCelda model={row.original.model} modelId={row.original.model_id} />,
  },
  {
    id: "campos",
    header: "Campos",
    cell: ({ row }) => {
      const campos = Object.keys(row.original.changes)
      return (
        <details className="min-w-48">
          <summary className="cursor-pointer text-sm">
            {campos.length <= 3 ? campos.join(", ") : `${campos.length} campos`}
          </summary>
          <TablaCambios cambios={row.original.changes} className="mt-2" />
        </details>
      )
    },
  },
  { id: "request", header: "Request", cell: ({ row }) => <LinkRequest requestId={row.original.request_id} /> },
]

function VistaCambios({ habilitado }: { habilitado: boolean }) {
  const [page, setPage] = useState(0)
  const [model, setModel] = useState("")
  const [action, setAction] = useState("")
  const [id, setId] = useState("")
  const [modelId, setModelId] = useState("")

  const modelos = useQuery<string[]>({
    queryKey: ["auditoria", "modelos"],
    queryFn: auditoriaApi.modelos,
    enabled: habilitado,
    staleTime: 60_000,
  })
  const filtros = { model, action, model_id: modelId }
  const consulta = useQuery<AuditCambio[]>({
    queryKey: ["auditoria", "cambios", filtros, page],
    queryFn: () => auditoriaApi.cambios({ ...filtros, limit: PAGE_SIZE, offset: page * PAGE_SIZE }),
    enabled: habilitado,
    placeholderData: keepPreviousData,
  })

  const buscar = (e: React.FormEvent) => {
    e.preventDefault()
    setModelId(id.trim())
    setPage(0)
  }

  return (
    <div className="space-y-4">
      <form onSubmit={buscar} className="flex flex-wrap items-end gap-3">
        <div className="w-48">
          <Label htmlFor="f-modelo">Tabla</Label>
          <Select
            id="f-modelo"
            value={model}
            onChange={(e) => {
              setModel(e.target.value)
              setPage(0)
            }}
          >
            <option value="">Todas</option>
            {modelos.data?.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </Select>
        </div>
        <div className="w-44">
          <Label htmlFor="f-tipo">Tipo</Label>
          <Select
            id="f-tipo"
            value={action}
            onChange={(e) => {
              setAction(e.target.value)
              setPage(0)
            }}
          >
            <option value="">Todos</option>
            <option value="create">Alta</option>
            <option value="update">Modificación</option>
            <option value="delete">Baja</option>
          </Select>
        </div>
        <div className="w-72">
          <Label htmlFor="f-id">ID del objeto</Label>
          <Input
            id="f-id"
            value={id}
            onChange={(e) => setId(e.target.value)}
            placeholder="12 o un UUID"
            className="font-mono"
            spellCheck={false}
          />
        </div>
        <Button type="submit" variant="secondary">
          Buscar
        </Button>
      </form>
      <DataTable
        columns={columnasCambios}
        data={consulta.data}
        cargando={consulta.isLoading || !habilitado}
        actualizando={consulta.isPlaceholderData}
        vacio="No hay cambios registrados con esos filtros."
      />
      <PaginacionServidor
        page={page}
        setPage={setPage}
        cantidad={consulta.data?.length ?? 0}
        cargando={consulta.isPlaceholderData}
      />
    </div>
  )
}

// ---------- Acciones (log) ----------

const columnasAcciones: ColumnDef<AuditAccion>[] = [
  { accessorKey: "created_at", header: "Fecha", cell: ({ row }) => <Fecha iso={row.original.created_at} /> },
  { id: "usuario", header: "Usuario", cell: ({ row }) => <UsuarioCelda user={row.original.user} /> },
  {
    accessorKey: "action",
    header: "Acción",
    cell: ({ row }) => <span className="font-mono text-xs font-medium">{row.original.action}</span>,
  },
  {
    id: "objeto",
    header: "Objeto",
    cell: ({ row }) => <ObjetoCelda model={row.original.model} modelId={row.original.model_id} />,
  },
  {
    id: "datos",
    header: "Datos",
    cell: ({ row }) =>
      row.original.data ? (
        <code className="block max-w-md truncate text-xs text-muted-foreground" title={JSON.stringify(row.original.data, null, 2)}>
          {JSON.stringify(row.original.data)}
        </code>
      ) : (
        <span className="text-muted-foreground">—</span>
      ),
  },
  { id: "request", header: "Request", cell: ({ row }) => <LinkRequest requestId={row.original.request_id} /> },
]

function VistaAcciones({ habilitado }: { habilitado: boolean }) {
  const [page, setPage] = useState(0)
  const [texto, setTexto] = useState("")
  const [action, setAction] = useState("")

  const consulta = useQuery<AuditAccion[]>({
    queryKey: ["auditoria", "acciones", action, page],
    queryFn: () => auditoriaApi.acciones({ action, limit: PAGE_SIZE, offset: page * PAGE_SIZE }),
    enabled: habilitado,
    placeholderData: keepPreviousData,
  })

  const buscar = (e: React.FormEvent) => {
    e.preventDefault()
    setAction(texto.trim())
    setPage(0)
  }

  return (
    <div className="space-y-4">
      <form onSubmit={buscar} className="flex flex-wrap items-end gap-3">
        <div className="w-72">
          <Label htmlFor="f-accion">Acción (empieza con)</Label>
          <Input
            id="f-accion"
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            placeholder="dictamen. o escrito.finalized"
            className="font-mono"
            spellCheck={false}
          />
        </div>
        <Button type="submit" variant="secondary">
          Buscar
        </Button>
      </form>
      <DataTable
        columns={columnasAcciones}
        data={consulta.data}
        cargando={consulta.isLoading || !habilitado}
        actualizando={consulta.isPlaceholderData}
        vacio="No hay acciones registradas con esos filtros."
      />
      <PaginacionServidor
        page={page}
        setPage={setPage}
        cantidad={consulta.data?.length ?? 0}
        cargando={consulta.isPlaceholderData}
      />
    </div>
  )
}

// ---------- Llamados externos (curl) ----------

const columnasLlamadas: ColumnDef<AuditLlamadaResumen>[] = [
  {
    accessorKey: "created_at",
    header: "Fecha",
    cell: ({ row }) => (
      <Fecha iso={row.original.created_at} href={`/admin/audit/${row.original.request_id}`} />
    ),
  },
  { id: "usuario", header: "Usuario", cell: ({ row }) => <UsuarioCelda user={row.original.user} /> },
  {
    accessorKey: "servicio",
    header: "Servicio",
    cell: ({ row }) => <ServicioBadge servicio={row.original.servicio} />,
  },
  { accessorKey: "method", header: "Método", cell: ({ row }) => <MetodoBadge method={row.original.method} /> },
  {
    accessorKey: "url",
    header: "URL",
    cell: ({ row }) => (
      <div className="max-w-md">
        <p className="truncate font-mono text-xs" title={row.original.url}>
          {row.original.url}
        </p>
        {row.original.error && (
          <p className="truncate text-xs text-destructive" title={row.original.error}>
            {row.original.error}
          </p>
        )}
      </div>
    ),
  },
  {
    accessorKey: "status_code",
    header: "Status",
    cell: ({ row }) => <StatusLlamada status={row.original.status_code} />,
  },
  {
    accessorKey: "duration_ms",
    header: "Duración",
    cell: ({ row }) => (
      <span className="whitespace-nowrap tabular-nums text-muted-foreground">
        {row.original.duration_ms} ms
      </span>
    ),
  },
  {
    accessorKey: "response_size",
    header: "Tamaño",
    cell: ({ row }) => (
      <span className="whitespace-nowrap tabular-nums text-muted-foreground">
        {row.original.response_size === null ? "—" : formatBytes(row.original.response_size)}
      </span>
    ),
  },
]

function VistaLlamadas({ habilitado }: { habilitado: boolean }) {
  const [page, setPage] = useState(0)
  const [servicio, setServicio] = useState("")
  const [soloErrores, setSoloErrores] = useState(false)
  const [texto, setTexto] = useState("")
  const [url, setUrl] = useState("")

  const filtros = { servicio, url, solo_errores: soloErrores }
  const consulta = useQuery<AuditLlamadaResumen[]>({
    queryKey: ["auditoria", "llamadas", filtros, page],
    queryFn: () =>
      auditoriaApi.llamadas({ ...filtros, limit: PAGE_SIZE, offset: page * PAGE_SIZE }),
    enabled: habilitado,
    placeholderData: keepPreviousData,
  })

  const buscar = (e: React.FormEvent) => {
    e.preventDefault()
    setUrl(texto.trim())
    setPage(0)
  }

  return (
    <div className="space-y-4">
      <form onSubmit={buscar} className="flex flex-wrap items-end gap-3">
        <div className="w-44">
          <Label htmlFor="f-servicio">Servicio</Label>
          <Select
            id="f-servicio"
            value={servicio}
            onChange={(e) => {
              setServicio(e.target.value)
              setPage(0)
            }}
          >
            <option value="">Todos</option>
            <option value="puma">PUMA</option>
            <option value="onlyoffice">ONLYOFFICE</option>
          </Select>
        </div>
        <div className="w-72">
          <Label htmlFor="f-url">URL</Label>
          <Input
            id="f-url"
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            placeholder="mis-expedientes, /command…"
            className="font-mono"
            spellCheck={false}
          />
        </div>
        <Button type="submit" variant="secondary">
          Buscar
        </Button>
        <label className="flex h-9 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={soloErrores}
            onChange={(e) => {
              setSoloErrores(e.target.checked)
              setPage(0)
            }}
            className="size-4 accent-primary"
          />
          Solo errores (status ≥ 400 o sin respuesta)
        </label>
      </form>
      <p className="text-xs text-muted-foreground">
        El request y la respuesta completos están en el detalle de cada request (clic en la fecha).
      </p>
      <DataTable
        columns={columnasLlamadas}
        data={consulta.data}
        cargando={consulta.isLoading || !habilitado}
        actualizando={consulta.isPlaceholderData}
        vacio="No hay llamados registrados con esos filtros."
      />
      <PaginacionServidor
        page={page}
        setPage={setPage}
        cantidad={consulta.data?.length ?? 0}
        cargando={consulta.isPlaceholderData}
      />
    </div>
  )
}
