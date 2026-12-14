import type { Movimiento } from "@/lib/movimientos"

/** Objeto de pronunciamiento, temática y criterio de actuación del movimiento (los que tenga). */
export function CatalogosMovimiento({ movimiento: m }: { movimiento: Movimiento }) {
  const items = [
    ["Objeto", m.objeto_pronunciamiento],
    ["Temática", m.tematica],
    ["Criterio", m.criterio_actuacion],
  ] as const
  const presentes = items.filter(([, item]) => item)
  if (presentes.length === 0) return null
  return (
    <dl className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
      {presentes.map(([etiqueta, item]) => (
        <div key={etiqueta} className="flex gap-1">
          <dt className="font-medium">{etiqueta}:</dt>
          <dd>{item!.descripcion}</dd>
        </div>
      ))}
    </dl>
  )
}
