"use client"

import { CatalogoAdmin } from "@/components/catalogo-admin"
import { objetosPronunciamientoApi } from "@/lib/catalogos"

export default function ObjetosPronunciamientoPage() {
  return (
    <CatalogoAdmin
      titulo="Objetos de pronunciamiento"
      descripcion="Catálogo de objetos de pronunciamiento."
      singular={{ articulo: "el", nombre: "objeto de pronunciamiento" }}
      queryKey="objetos-pronunciamiento"
      api={objetosPronunciamientoApi}
      conFechas
    />
  )
}
