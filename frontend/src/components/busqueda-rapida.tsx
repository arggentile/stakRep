"use client"

import { useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import {
  ArrowRightLeft,
  FilePlus,
  FileSignature,
  FileText,
  FolderOpen,
  FolderPlus,
  Landmark,
  ListChecks,
  Loader2,
  Search,
  ShieldCheck,
  Tags,
  type LucideIcon,
} from "lucide-react"
import { escritosApi } from "@/lib/escritos"
import { expedientesApi, UUID_V4, type Expediente } from "@/lib/expedientes"
import { useDebounced } from "@/lib/use-debounced"
import { useUsuarioActual } from "@/lib/use-usuario-actual"
import { useAuth } from "@/stores/auth"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command"
import { DialogDescription, DialogTitle } from "@/components/ui/dialog"

interface Destino {
  titulo: string
  href: string
  icono: LucideIcon
  palabras?: string[]
  soloAdmin?: boolean
}

const PANTALLAS: Destino[] = [
  { titulo: "Expedientes", href: "/expedientes", icono: FolderOpen, palabras: ["causas"] },
  {
    titulo: "Movimientos",
    href: "/movimientos",
    icono: ArrowRightLeft,
    palabras: ["estados", "secretaría"],
  },
  { titulo: "Escritos", href: "/escritos", icono: FileText, palabras: ["documentos", "docx"] },
  {
    titulo: "Firma digital",
    href: "/firma",
    icono: FileSignature,
    palabras: ["firmar", "pdf", "certificado", "token"],
  },
  { titulo: "Mis expedientes en PUMA", href: "/puma/mis-expedientes", icono: Landmark },
  {
    titulo: "Temáticas",
    href: "/admin/tematicas",
    icono: Tags,
    palabras: ["admin", "catálogo"],
    soloAdmin: true,
  },
  {
    titulo: "Criterios de actuación",
    href: "/admin/criterios-actuacion",
    icono: ListChecks,
    palabras: ["admin", "catálogo"],
    soloAdmin: true,
  },
  {
    titulo: "Objetos de pronunciamiento",
    href: "/admin/objetos-pronunciamiento",
    icono: ListChecks,
    palabras: ["admin", "catálogo"],
    soloAdmin: true,
  },
  {
    titulo: "Auditoría",
    href: "/admin/audit",
    icono: ShieldCheck,
    palabras: ["admin", "log", "cambios", "historial"],
    soloAdmin: true,
  },
]

const ACCIONES: Destino[] = [
  { titulo: "Nuevo expediente", href: "/expedientes/nuevo", icono: FolderPlus, palabras: ["crear"] },
  { titulo: "Redactar escrito", href: "/escritos/nuevo", icono: FilePlus, palabras: ["nuevo", "crear"] },
]

/** Cuántos expedientes recientes se ofrecen en la búsqueda (el resto, por UUID de PUMA). */
const RECIENTES = 50
/** Cuántos escritos se ofrecen: los que coinciden con lo tipeado (o los más recientes). */
const ESCRITOS = 20

/**
 * Paleta de búsqueda rápida (Ctrl+K / ⌘K): saltar a pantallas, ejecutar acciones y abrir
 * escritos o expedientes. El filtrado lo hace cmdk en el cliente sobre lo ya cargado; si lo
 * tipeado es un UUID de PUMA, además se le pregunta a la API.
 */
export function BusquedaRapida() {
  const router = useRouter()
  const token = useAuth((s) => s.token)
  const esAdmin = !!useUsuarioActual().data?.is_admin
  const [abierta, setAbierta] = useState(false)
  const [texto, setTexto] = useState("")

  // Atajo global. Se registra una sola vez; `toggle` funciona aunque el foco esté en un input.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        setAbierta((a) => !a)
      }
    }
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [])

  // Solo se consulta con la paleta abierta. Los escritos se buscan en el servidor con lo tipeado
  // (sin texto, los más recientes); cmdk después filtra/ordena sobre esa página.
  const conSesion = abierta && !!token
  const qEscritos = useDebounced(texto.trim())
  const escritos = useQuery({
    queryKey: ["escritos", "busqueda-rapida", qEscritos],
    queryFn: () => escritosApi.listar({ limit: ESCRITOS, offset: 0, q: qEscritos }),
    select: (p) => p.items,
    enabled: conSesion,
    placeholderData: keepPreviousData,
  })
  const expedientes = useQuery<Expediente[]>({
    queryKey: ["expedientes", "busqueda-rapida"],
    queryFn: () => expedientesApi.listar({ limit: RECIENTES, offset: 0 }),
    enabled: conSesion,
  })

  const uuid = texto.trim().toLowerCase()
  const esUuid = UUID_V4.test(uuid)
  const porPuma = useQuery<Expediente[]>({
    queryKey: ["expedientes", 0, uuid],
    queryFn: () => expedientesApi.listar({ limit: 20, offset: 0, puma: uuid }),
    enabled: conSesion && esUuid,
  })

  // Expedientes a mostrar: los recientes + los encontrados por UUID, sin repetir.
  const listaExpedientes = [
    ...(porPuma.data ?? []),
    ...(expedientes.data ?? []).filter((e) => !porPuma.data?.some((p) => p.id === e.id)),
  ]
  const buscando = escritos.isFetching || expedientes.isFetching || porPuma.isFetching

  const ir = (href: string) => {
    setAbierta(false)
    router.push(href)
  }

  const cambiarAbierta = (v: boolean) => {
    setAbierta(v)
    if (!v) setTexto("")
  }

  return (
    <>
      <Button
        variant="outline"
        size="sm"
        onClick={() => setAbierta(true)}
        className="h-8 w-full justify-start gap-2 text-muted-foreground sm:w-64"
      >
        <Search />
        <span className="flex-1 text-left font-normal">Buscar…</span>
        <kbd className="pointer-events-none hidden select-none items-center gap-0.5 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium sm:inline-flex">
          Ctrl K
        </kbd>
      </Button>

      <CommandDialog open={abierta} onOpenChange={cambiarAbierta}>
        <DialogTitle className="sr-only">Búsqueda rápida</DialogTitle>
        <DialogDescription className="sr-only">
          Buscá pantallas, acciones, escritos o expedientes y elegí con Enter.
        </DialogDescription>
        <CommandInput
          value={texto}
          onValueChange={setTexto}
          placeholder="Buscá un escrito, expediente, pantalla o acción…"
        />
        <CommandList className="max-h-[60vh]">
          <CommandEmpty>
            {buscando ? "Buscando…" : esUuid ? "No hay un expediente con ese ID de PUMA." : "Sin resultados."}
          </CommandEmpty>

          {buscando && (
            <div className="flex items-center gap-2 px-4 py-2 text-xs text-muted-foreground">
              <Loader2 className="size-3.5 animate-spin" />
              Buscando…
            </div>
          )}

          <CommandGroup heading="Ir a">
            {PANTALLAS.filter((d) => !d.soloAdmin || esAdmin).map((d) => (
              <ItemDestino key={d.href} destino={d} onSelect={ir} />
            ))}
          </CommandGroup>

          {token && (
            <CommandGroup heading="Acciones">
              {ACCIONES.map((d) => (
                <ItemDestino key={d.href} destino={d} onSelect={ir} />
              ))}
            </CommandGroup>
          )}

          {(escritos.data?.length ?? 0) > 0 && (
            <>
              <CommandSeparator />
              <CommandGroup heading="Escritos">
                {escritos.data!.map((e) => (
                  <CommandItem
                    key={e.id}
                    value={`escrito-${e.id} ${e.referencia} ${e.asunto}`}
                    keywords={[e.tipo, e.estado]}
                    onSelect={() =>
                      ir(e.estado === "finalizado" ? `/escritos/${e.id}` : `/escritos/${e.id}/redactar`)
                    }
                  >
                    <FileText />
                    <div className="min-w-0 flex-1">
                      <p className="truncate">{e.asunto}</p>
                      <p className="truncate font-mono text-xs text-muted-foreground">
                        {e.referencia} · <span className="capitalize">{e.tipo}</span>
                      </p>
                    </div>
                    <Badge variant={e.estado === "finalizado" ? "exito" : "advertencia"}>
                      {e.estado === "finalizado" ? "Finalizado" : "Borrador"}
                    </Badge>
                  </CommandItem>
                ))}
              </CommandGroup>
            </>
          )}

          {listaExpedientes.length > 0 && (
            <>
              <CommandSeparator />
              <CommandGroup heading="Expedientes">
                {listaExpedientes.map((e) => (
                  <CommandItem
                    key={e.id}
                    value={`expediente-${e.id} #${e.id} ${e.id_expediente_puma}`}
                    onSelect={() => ir(`/expedientes/${e.id}`)}
                  >
                    <FolderOpen />
                    <span className="text-muted-foreground">#{e.id}</span>
                    <span className="truncate font-mono text-xs">{e.id_expediente_puma}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            </>
          )}
        </CommandList>
        <div className="flex items-center gap-4 whitespace-nowrap border-t px-3 py-2 text-xs text-muted-foreground [&>span]:inline-flex [&>span]:items-center [&>span]:gap-1">
          <span>
            <Kbd>↑</Kbd> <Kbd>↓</Kbd> moverse
          </span>
          <span>
            <Kbd>Enter</Kbd> abrir
          </span>
          <span>
            <Kbd>Esc</Kbd> cerrar
          </span>
          <span className="ml-auto hidden truncate md:inline-flex">Pegá un UUID de PUMA para buscar</span>
        </div>
      </CommandDialog>
    </>
  )
}

function ItemDestino({ destino, onSelect }: { destino: Destino; onSelect: (href: string) => void }) {
  const Icono = destino.icono
  return (
    <CommandItem
      value={destino.titulo}
      keywords={destino.palabras}
      onSelect={() => onSelect(destino.href)}
    >
      <Icono />
      {destino.titulo}
    </CommandItem>
  )
}

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded border bg-muted px-1 font-mono text-[10px] font-medium">{children}</kbd>
  )
}
