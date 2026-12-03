"use client"

import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import { apiGet, PostListItem, Category } from "@/lib/api"
import { formatDate } from "@/lib/utils"
import { useState } from "react"

export default function HomePage() {
  const [categoryId, setCategoryId] = useState<number | null>(null)

  const { data: categories } = useQuery<Category[]>({
    queryKey: ["categories"],
    queryFn: () => apiGet<Category[]>("/categories"),
  })

  const { data: posts, isLoading } = useQuery<PostListItem[]>({
    queryKey: ["posts", categoryId],
    queryFn: () =>
      apiGet<PostListItem[]>(
        categoryId ? `/posts?category_id=${categoryId}` : "/posts",
      ),
  })

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Posts recientes</h1>
          <p className="mt-1 text-slate-500">Lo último que se publicó.</p>
        </div>
      </header>

      <div className="flex flex-wrap gap-2">
        <FilterChip active={categoryId === null} onClick={() => setCategoryId(null)}>
          Todas
        </FilterChip>
        {categories?.map((c) => (
          <FilterChip
            key={c.id}
            active={categoryId === c.id}
            onClick={() => setCategoryId(c.id)}
          >
            {c.name}
          </FilterChip>
        ))}
      </div>

      {isLoading ? (
        <p className="text-slate-500">Cargando…</p>
      ) : posts && posts.length > 0 ? (
        <ul className="space-y-3">
          {posts.map((p) => (
            <li key={p.id}>
              <Link
                href={`/posts/${p.id}`}
                className="block rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-brand-500 hover:shadow"
              >
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <span className="inline-block rounded bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
                      {p.category.name}
                    </span>
                    <h2 className="mt-2 text-lg font-semibold text-slate-900">{p.title}</h2>
                    <p className="mt-1 text-sm text-slate-500">
                      Por {p.author.name} · {formatDate(p.created_at)}
                    </p>
                  </div>
                  <div className="shrink-0 text-right text-xs text-slate-500">
                    <p>{p.comments_count} comentarios</p>
                    <p>{p.attachments_count} adjuntos</p>
                  </div>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center">
          <p className="text-slate-600">Todavía no hay posts.</p>
          <Link
            href="/posts/new"
            className="mt-3 inline-block text-sm font-medium text-brand-600 hover:text-brand-700"
          >
            Crear el primero →
          </Link>
        </div>
      )}
    </div>
  )
}

function FilterChip({
  active,
  children,
  onClick,
}: {
  active: boolean
  children: React.ReactNode
  onClick: () => void
}) {
  return (
    <button
      onClick={onClick}
      className={
        "rounded-full border px-3 py-1 text-sm transition " +
        (active
          ? "border-brand-500 bg-brand-500 text-white"
          : "border-slate-300 bg-white text-slate-700 hover:border-slate-400")
      }
    >
      {children}
    </button>
  )
}
