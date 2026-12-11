"use client"

import type { Movimiento } from "@/lib/movimientos"
import { Adjuntos } from "@/components/adjuntos/adjuntos"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"

export function AdjuntosMovimientoDialog({
  movimiento,
  onCerrar,
}: {
  movimiento: Movimiento | null
  onCerrar: () => void
}) {
  return (
    <Dialog open={!!movimiento} onOpenChange={(v) => !v && onCerrar()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Adjuntos del movimiento</DialogTitle>
          <DialogDescription className="line-clamp-2">{movimiento?.descripcion}</DialogDescription>
        </DialogHeader>
        {movimiento && <Adjuntos base={`/movimientos-expediente/${movimiento.id}`} />}
      </DialogContent>
    </Dialog>
  )
}
