import { redirect } from "next/navigation"

/** La pantalla de inicio es la vista de expedientes. */
export default function HomePage() {
  redirect("/expedientes")
}
