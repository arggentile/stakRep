import { redirect } from "next/navigation"

/** Ruta vieja: los movimientos de PUMA ahora son una pestaña de la ficha del expediente. */
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  redirect(`/expedientes/${encodeURIComponent(id)}?tab=movimientos-puma`)
}
