"use client"

import { use, useEffect, useRef, useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  apiDelete,
  apiGet,
  apiPost,
  apiUpload,
  downloadUrl,
  PostDetail,
  Attachment,
  Comment,
  User,
} from "@/lib/api"
import { useAuth } from "@/stores/auth"
import { Button } from "@/components/ui/button"
import { Textarea, Label, FieldError } from "@/components/ui/input"
import { formatBytes, formatDate } from "@/lib/utils"

export default function PostDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  const postId = Number(id)
  const router = useRouter()
  const qc = useQueryClient()
  const { token, hydrate } = useAuth()

  useEffect(() => {
    hydrate()
  }, [hydrate])

  const { data: me } = useQuery<User>({
    queryKey: ["me", token],
    queryFn: () => apiGet<User>("/auth/me"),
    enabled: !!token,
    retry: false,
  })

  const { data: post, isLoading } = useQuery<PostDetail>({
    queryKey: ["post", postId],
    queryFn: () => apiGet<PostDetail>(`/posts/${postId}`),
  })

  const deletePost = useMutation({
    mutationFn: () => apiDelete(`/posts/${postId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["posts"] })
      router.push("/")
    },
  })

  if (isLoading) return <p className="text-slate-500">Cargando…</p>
  if (!post) return <p className="text-slate-500">No encontrado.</p>

  const isAuthor = me?.id === post.author.id

  return (
    <article className="mx-auto max-w-3xl space-y-8">
      <header>
        <Link href="/" className="text-sm text-brand-600 hover:underline">
          ← Volver
        </Link>
        <div className="mt-3 flex items-start justify-between gap-4">
          <div>
            <span className="inline-block rounded bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
              {post.category.name}
            </span>
            <h1 className="mt-2 text-3xl font-bold tracking-tight">{post.title}</h1>
            <p className="mt-2 text-sm text-slate-500">
              Por {post.author.name} · {formatDate(post.created_at)}
            </p>
          </div>
          {isAuthor && (
            <Button
              variant="danger"
              size="sm"
              onClick={() => {
                if (confirm("¿Borrar este post? Sus comentarios y adjuntos también se borran."))
                  deletePost.mutate()
              }}
              disabled={deletePost.isPending}
            >
              Borrar
            </Button>
          )}
        </div>
      </header>

      <div className="prose max-w-none whitespace-pre-wrap text-slate-800">
        {post.content}
      </div>

      <AttachmentsSection postId={postId} attachments={post.attachments} isAuthor={isAuthor} />

      <CommentsSection postId={postId} comments={post.comments} loggedIn={!!token} />
    </article>
  )
}

function AttachmentsSection({
  postId,
  attachments,
  isAuthor,
}: {
  postId: number
  attachments: Attachment[]
  isAuthor: boolean
}) {
  const qc = useQueryClient()
  const inputRef = useRef<HTMLInputElement>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)

  const upload = useMutation({
    mutationFn: (file: File) => apiUpload<Attachment>(`/posts/${postId}/attachments`, file),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["post", postId] })
      qc.invalidateQueries({ queryKey: ["posts"] })
      setUploadError(null)
      if (inputRef.current) inputRef.current.value = ""
    },
    onError: (e) => setUploadError(e instanceof Error ? e.message : "Error"),
  })

  const deleteAttachment = useMutation({
    mutationFn: (attId: number) => apiDelete(`/attachments/${attId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["post", postId] })
      qc.invalidateQueries({ queryKey: ["posts"] })
    },
  })

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <h2 className="text-lg font-semibold">Adjuntos ({attachments.length})</h2>

      {attachments.length > 0 && (
        <ul className="mt-4 space-y-2">
          {attachments.map((a) => (
            <li
              key={a.id}
              className="flex items-center justify-between gap-3 rounded border border-slate-200 p-3"
            >
              <div className="min-w-0">
                <a
                  href={downloadUrl(a.id)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="truncate text-sm font-medium text-brand-600 hover:underline"
                >
                  {a.filename}
                </a>
                <p className="text-xs text-slate-500">
                  {a.content_type} · {formatBytes(a.size)}
                </p>
              </div>
              {isAuthor && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => deleteAttachment.mutate(a.id)}
                  disabled={deleteAttachment.isPending}
                >
                  Quitar
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      {isAuthor && (
        <div className="mt-4 border-t border-slate-200 pt-4">
          <Label htmlFor="file">Subir archivo (máx 10 MB — imágenes, PDF, zip, txt)</Label>
          <div className="mt-1 flex items-center gap-2">
            <input
              ref={inputRef}
              id="file"
              type="file"
              className="block w-full text-sm text-slate-600 file:mr-4 file:rounded file:border-0 file:bg-brand-50 file:px-4 file:py-2 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100"
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) upload.mutate(file)
              }}
              disabled={upload.isPending}
            />
          </div>
          {upload.isPending && <p className="mt-2 text-sm text-slate-500">Subiendo…</p>}
          <FieldError>{uploadError}</FieldError>
        </div>
      )}
    </section>
  )
}

function CommentsSection({
  postId,
  comments,
  loggedIn,
}: {
  postId: number
  comments: Comment[]
  loggedIn: boolean
}) {
  const qc = useQueryClient()
  const [body, setBody] = useState("")
  const [error, setError] = useState<string | null>(null)

  const addComment = useMutation({
    mutationFn: () => apiPost<Comment>(`/posts/${postId}/comments`, { body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["post", postId] })
      qc.invalidateQueries({ queryKey: ["posts"] })
      setBody("")
      setError(null)
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Error"),
  })

  return (
    <section>
      <h2 className="text-lg font-semibold">Comentarios ({comments.length})</h2>

      {loggedIn ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (body.trim()) addComment.mutate()
          }}
          className="mt-4"
        >
          <Textarea
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Escribí un comentario…"
            rows={3}
          />
          <FieldError>{error}</FieldError>
          <div className="mt-2">
            <Button type="submit" size="sm" disabled={addComment.isPending || !body.trim()}>
              {addComment.isPending ? "Enviando…" : "Comentar"}
            </Button>
          </div>
        </form>
      ) : (
        <p className="mt-3 text-sm text-slate-500">
          <Link href="/login" className="text-brand-600 hover:underline">
            Entrá
          </Link>{" "}
          para dejar un comentario.
        </p>
      )}

      <ul className="mt-6 space-y-4">
        {comments.map((c) => (
          <li key={c.id} className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between">
              <p className="text-sm font-medium text-slate-900">{c.author.name}</p>
              <p className="text-xs text-slate-500">{formatDate(c.created_at)}</p>
            </div>
            <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{c.body}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}
