"use client"

import { usePathname } from "next/navigation"
import { cn } from "@/lib/utils"

/**
 * Next vuelve a montar el template en cada navegación (a diferencia del layout),
 * así que la animación de entrada corre en cada cambio de pantalla.
 *
 * Ojo con `transform` (slide): mientras está aplicado, este div pasa a ser el contenedor de los
 * `position: fixed` de adentro. Por eso no se usa `fill-mode-both` y en el editor ONLYOFFICE
 * (que es `fixed inset-0` y mide su tamaño al iniciar) solo se hace fundido.
 */
export default function Template({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const pantallaCompleta = /^\/escritos\/[^/]+\/redactar\/?$/.test(pathname)

  return (
    <div
      className={cn(
        "animate-in fade-in-0 duration-300 ease-out motion-reduce:animate-none",
        !pantallaCompleta && "slide-in-from-bottom-2",
      )}
    >
      {children}
    </div>
  )
}
