"use client"

import { CatalogoAdmin } from "@/components/catalogo-admin"
import { tematicasApi } from "@/lib/catalogos"

export default function TematicasPage() {
  return (
    <CatalogoAdmin
      titulo="Temáticas"
      descripcion="Catálogo de temáticas."
      singular={{ articulo: "la", nombre: "temática" }}
      queryKey="tematicas"
      api={tematicasApi}
    />
  )
}
