"use client"

import { CatalogoAdmin } from "@/components/catalogo-admin"
import { criteriosActuacionApi } from "@/lib/catalogos"

export default function CriteriosActuacionPage() {
  return (
    <CatalogoAdmin
      titulo="Criterios de actuación"
      descripcion="Catálogo de criterios de actuación."
      singular={{ articulo: "el", nombre: "criterio de actuación" }}
      queryKey="criterios-actuacion"
      api={criteriosActuacionApi}
      conFechas
    />
  )
}
