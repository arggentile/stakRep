# CLAUDE.md

Starter FastAPI + Next.js 15 + Postgres 16 + ONLYOFFICE Docs 10 (editor .docx embebido).
Dominios: **escritos** (Escrito, EscritoEvento: documentos .docx desde plantilla, editados en
ONLYOFFICE y finalizados), **expedientes/movimientos** (vinculados a PUMA), **firma** y
**dictámenes**. `User` y `Attachment` son la base heredada del starter (el blog se quitó en la
migración 019).
El módulo de escritos es un port de una app PHP/Yii (`OnlyOffice.php`, `EscritoService.php`).

## Arquitectura

- `backend/app/routers/*` → endpoints. `onlyoffice/service.py` → lógica del ciclo de vida del
  escrito. `onlyoffice/client.py` → todo lo que habla con el Document Server (JWT, firmas, HTTP).
  `onlyoffice/templates.py` → relleno de plantillas `app/templates/*.docx`.
- Sesión SQLModel **sincrónica** (`get_session`) aun dentro de endpoints `async`.
- Schemas en `app/schemas.py`; los de escritos están definidos inline en `routers/escritos.py`.
- `OnlyOfficeClient` es un singleton creado en el `lifespan` de `main.py`; se inyecta con
  `Depends(get_client)`. Nunca instanciarlo a mano.
- Los clientes HTTP hacia servicios externos (PUMA, ONLYOFFICE) son `ClienteAuditado`
  (`app/audit/http.py`), no `httpx.AsyncClient`: cada llamado queda en `auditcurl` con request y
  respuesta (credenciales enmascaradas) colgado del `AuditEntry` del request. Usalo también para
  cualquier servicio nuevo.
- Frontend: todas las páginas son client components (`"use client"`). Data fetching con TanStack
  Query; auth con token JWT en `localStorage` + store Zustand (`stores/auth.ts`). Las páginas
  protegidas llaman `hydrate()` y redirigen a `/login` si no hay token.
- `lib/api.ts` es el cliente HTTP genérico (JSON) y contiene los tipos TS de usuario y adjunto;
  `lib/escritos.ts` usa `fetch` directo porque necesita multipart/form-urlencoded/blob.

### Tres direcciones de tráfico con ONLYOFFICE (la fuente #1 de bugs)

| Dirección | URL usada | Valor en Docker |
|---|---|---|
| navegador → ONLYOFFICE (api.js) | `ONLYOFFICE_PUBLIC_URL` | `http://localhost:8081` |
| ONLYOFFICE → backend (descarga doc, callback) | `APP_INTERNAL_URL` | `http://backend:8000` |
| backend → ONLYOFFICE (command, converter, descarga) | `ONLYOFFICE_INTERNAL_URL` | `http://onlyoffice` |

Si corrés el backend fuera de Docker, ONLYOFFICE no puede llegar a `backend:8000` y el editor
falla al abrir o nunca guarda. Para tocar escritos, usá el stack completo en Docker.

### Flujo de guardado/finalización (leer `service.py` antes de tocarlo)

1. Front pide `POST /escritos/{id}/guardar` → backend genera nonce, manda `forcesave` con
   `userdata=nonce` y hace polling de la DB (hasta 25 s) esperando `guardado_nonce_ok == nonce`.
2. ONLYOFFICE llama `POST /onlyoffice/callback` (status 6) en **otro request**, baja el archivo
   y marca el nonce como confirmado.
3. Si no se confirma y se pidió finalizar → `finalizar_pendiente=1`; se finaliza cuando llegue el
   callback de cierre de sesión (status 2 o 4).
4. Tras status 2 se **rota `doc_key`**. Callbacks con una key vieja se ignoran a propósito.

Los endpoints `/onlyoffice/*` no tienen usuario: se autentican con HMAC en la query
(clave derivada `oolab-url-v1`) + JWT con `ONLYOFFICE_JWT_SECRET` y chequeo de `operation`.

### PUMA

- `mis-expedientes` responde `{success, data: {items: [...], links, paginado}}`; cada ítem trae
  `id_expediente` (UUID v4), `numero_expediente`, `caratula`, `estado_expediente`, `fuero`, etc.
  `extraerPaginaPuma` (`components/puma/mis-expedientes-tabla.tsx`) lo interpreta.
- Organismos (secretarías): `PumaClient.organismos(descripcion)` → `GET /puma/organismos`. Vive
  en otro servicio ("principal"), con URL completa en `PUMA_ORGANISMOS_URL` (no usa el patrón del
  gateway ni la persona). El movimiento guarda `id_secretaria` + `secretaria` (copia de la
  descripción; van juntos). En el front: `components/puma/select-organismo.tsx` (cmdk).
- `GET /expedientes?id_expediente_puma=a&id_expediente_puma=b` (repetible) dice qué expedientes
  de PUMA ya tienen expediente local.
- **Envíos a PUMA** (`app/puma/envios.py`, `routers/envios_puma.py`): todo lo que se manda a
  PUMA pasa por `envios.enviar()`, que lo registra en la tabla única `envio_puma` (`operacion`,
  `estado` pendiente/enviado/error, vínculos locales opcionales y JSONB `datos`/`archivos`/
  `respuesta`). La fila se commitea como `pendiente` antes de llamar y queda aunque PUMA
  rechace. Una operación nueva = otra función `armar_*` + `enviar()`, sin tocar la tabla.
  Hoy existe `POST /puma/envios/ingreso-simple` (port de `actionEnvioSimple` /
  `getArmarJsonFromPost`: body `ExpedienteMovimiento` + `ArchivosAdjuntos` +
  `ExpedienteMovimientoFirmante`). El formato de cada archivo (`Archivo.para_puma`) es un
  supuesto: falta portar `getArchivoFromSingleUploadedInstance`. Los firmantes son personas de
  PUMA (`id_persona_puma`, repetible) elegidas con `components/puma/select-empleados.tsx`
  (`GET /puma/empleados`, servicio "persona" con URL completa en `PUMA_EMPLEADOS_URL`, igual
  que organismos); sin `signed_file` usa el último
  PDF firmado del escrito (propio) del movimiento. Front: `/expedientes/[id]/envio-simple`
  (`?movimiento=` precarga) y el historial en `components/envios-puma/envios-puma.tsx`.
  El combo de organismo del envío usa `GET /puma/expedientes/{id_puma}/organismos-habilitados`
  (`select-organismo-habilitado.tsx`, filtra local); `SelectOrganismo` sigue para secretarías.
  El combo de tipo de escrito sale de `GET /puma/expedientes/{id_puma}/tipos-movimiento`
  (`tipos-movimientos-by-organismo`, pide `id_organismo`). `rol_origen` es siempre
  `DEFENSOR` (`ROL_ORIGEN` en `puma/client.py`): no lo elige el usuario.

### Firma digital de PDF (port de `syncfirma`, ver `firma.md`)

- `app/firma/` (tokens, limite, service) + `routers/firma.py` (web) y `routers/sync_firma.py`
  (firmador externo, mismo contrato que el módulo Yii). Pantalla `/firma`.
- Solo se firman escritos **finalizados**; el escrito no se toca: el PDF base y los firmados van
  en `ESCRITOS_DIR/{id}/escrito.pdf` y `firmas/`, cada firma es una fila de `firma_escrito`.
- `/sync-firma/*` se autentica con un JWT propio por carpeta (`aud=syncfirma`, hash en la
  carpeta: reemitir invalida el anterior), no con el login. `firma_limite` (rate limit) se
  escribe con upsert de Core: los tests lo borran a mano.
- El firmador PJRN se abre bajando un `.cp-sign` v3 con un JWT RS256 (`FIRMA_RSA_*`). La clave
  privada vive en `backend/secrets/` (gitignored): nunca commitearla ni copiarla a otro lado.

### Adjuntos

- `Attachment` (fila + archivo en `UPLOAD_DIR`) se vincula con `expediente_adjunto` o
  `movimiento_adjunto` (PK = `id_attachment`: un adjunto es de un solo dueño). Lógica en
  `app/adjuntos.py`, endpoints en `routers/adjuntos.py` (`/expedientes/{id}/adjuntos`,
  `/movimientos-expediente/{id}/adjuntos`); la descarga es `GET /attachments/{id}/download` (con
  login). Sin ownership, como expedientes y movimientos.
- Borrar el vínculo, el movimiento o el expediente borra también el adjunto y su archivo (los
  archivos se borran del disco después del commit). Front: `components/adjuntos/adjuntos.tsx`.

### Movimientos de expediente

- Lógica en `app/movimientos/service.py` (el router solo traduce `NoEncontradoError`/`ConflictoError`
  a 404/409). `crear_con_escrito` valida el movimiento **antes** de crear el escrito y, si el
  vínculo falla, lo descarta con `onlyoffice.service.descartar_escrito`.
- Un escrito se vincula a un solo movimiento (`id_escrito` UNIQUE) y tiene que ser del usuario.
  Vincular, desvincular o borrar el movimiento deja un `EscritoEvento` en el escrito.
- El movimiento guarda copias `tipo_escrito` y `asunto` del escrito, y `id_destinatario` (FK
  `user`). Al crear el escrito desde el movimiento se elige un usuario y en el escrito/plantilla
  se escribe su `name` (`escrito.destinatario` sigue siendo texto). Al vincular un escrito
  existente se copian tipo y asunto si no vinieron.
- El movimiento tiene además `id_objeto_pronunciamiento`, `id_tematica` e `id_criterio_actuacion`
  (opcionales, FK `RESTRICT` a los catálogos de `/admin/*`): borrar un ítem en uso da 409.
  Front: `components/movimientos/select-catalogo.tsx` (misma queryKey que el admin).
- Los estados (`/estados-movimiento`) los crea solo un admin (`make admin email=...`).
- El editor (`/escritos/{id}/redactar?volver=/ruta`) vuelve a `volver` al guardar o finalizar;
  solo acepta rutas internas.
- Los tests usan la DB de desarrollo. El fixture de sesión `_limpiar_db` (`tests/limpieza.py`)
  registra cada INSERT del ORM hecho en el proceso de pytest y lo borra al final de la corrida
  (con las carpetas de los escritos). Los INSERT con Core (`insert(...)`, como el audit trail)
  no se registran: esos los tiene que borrar el test.

## Comandos

Todo se opera con `make` desde la raíz (`make help` lista todo). Los comandos de backend corren
**dentro del contenedor**, así que el stack tiene que estar arriba.

```bash
make setup                      # primera vez: genera .env con secretos y levanta todo
make up / make down             # up espera a que ONLYOFFICE esté healthy (~2:30 min la 1ª vez)
make test                       # pytest (necesita la DB levantada)
make lint && make fmt           # ruff check / ruff format
make migration m="descripcion"  # alembic autogenerate — REVISAR el archivo generado
make migrate / make migrate-down
make psql                       # psql dentro del contenedor db
make estado                     # ps + verifica conectividad backend → onlyoffice
```

Frontend: no hay linter ni tests configurados; para chequear tipos:
`docker compose exec frontend pnpm exec tsc --noEmit`.

Tras cambiar `pyproject.toml` o `package.json`: `docker compose up -d --build -V <servicio>`.
`.venv` y `node_modules` son volúmenes anónimos; sin `-V` el contenedor sigue con las deps viejas.

## Convenciones

- Idioma: los dominios están en español (`crear`, `guardar`, `estado`, `borrador`); `User` y
  `Attachment` quedaron en inglés. Respetá el idioma del módulo que tocás. Mensajes de error y UI
  en español rioplatense (voseo: "No sos el autor", "Elegí un estado").
- Errores de API: `HTTPException` con `detail` string en español; el front muestra `detail` tal cual.
- Ownership: en escritos (y dictámenes), un recurso ajeno devuelve **404** (`_buscar_propio`).
- Escritos: `estado` es string (`"borrador"`/`"finalizado"`); `sesion_activa` y
  `finalizar_pendiente` son int 0/1 (herencia del port). No cambiarlos a bool sin migración y sin
  actualizar `lib/escritos.ts`.
- Todo cambio relevante de un escrito deja un `EscritoEvento` vía `_evento(...)` (es el log que
  muestra la UI en `/escritos/[id]`).
- Fechas siempre TZ-aware (`utcnow()` de `models.py`). Columnas `DateTime(timezone=True)`.
- Ruff: line-length 100, reglas `E,F,I,N,W,B,UP`. Imports ordenados por ruff.
- Front: alias `@/` → `src/`. UI con **shadcn/ui** (estilo new-york, Tailwind v3, íconos lucide):
  componentes en `components/ui`. Agregar nuevos con
  `docker compose exec frontend pnpm dlx shadcn@2.3.0 add <comp>` (2.3.0 = última con Tailwind v3;
  si falla con `ERR_PNPM_UNEXPECTED_STORE`, anteponer `npm_config_store_dir=/root/.local/share/pnpm/store/v3`).
  `button` acepta además los alias viejos (`primary`, `danger`, `md`) y `ui/input` re-exporta
  `Textarea`, `Select`, `Label`, `FieldError`.
- Colores: usar los tokens del tema (`bg-primary`, `text-muted-foreground`, `border`…) definidos en
  `globals.css`; `brand-*` es la misma escala índigo que `--primary` (la usan las páginas viejas). Sombra de tarjetas/tablas: `shadow-suave`.
- Layout: `components/app-shell.tsx` (sidebar + breadcrumbs). Las secciones del menú están en
  `app-sidebar.tsx` y los nombres de las migas en `app-breadcrumbs.tsx` (agregar ahí las rutas
  nuevas). Login/registro y el editor ONLYOFFICE se muestran sin sidebar.
- Listados: `components/data-table.tsx` (TanStack Table **v8**; la v9 cambió la API). `DataTable`
  ordena/filtra/pagina en el cliente; para paginación del servidor usar `placeholderData:
  keepPreviousData` + `actualizando={isPlaceholderData}` y `<Paginacion cargando=...>`.
  Los listados paginados nuevos usan `paginar()` de `app/paginacion.py` (deja el total en el
  header `X-Total-Count`, expuesto por CORS) y en el front `apiGetPagina` + `paginasDe` (ver
  `/escritos`, `/firma`, movimientos del expediente). La búsqueda va al servidor (`q` +
  `useDebounced` + `CampoBusqueda`), no al buscador local de `DataTable`.
- Animación entre pantallas en `app/template.tsx`. No poner `transform` persistente ahí
  (`fill-mode-both`): rompe los `position: fixed` de adentro (editor, modales).
- Búsqueda rápida (Ctrl+K) en `components/busqueda-rapida.tsx` (cmdk). Pantallas y acciones están
  en `PANTALLAS`/`ACCIONES`; al agregar una sección nueva, sumala ahí y en `app-sidebar.tsx`.
  Formularios con react-hook-form + zod. Tras mutaciones, invalidar las queryKeys afectadas
  (`["escrito", id]`, `["escritos"]`, etc.).
- Descargas que requieren auth: `fetch` + blob (ver `escritosApi.descargar`), no `<a href>`.
  El backend expone `Content-Disposition` por CORS para eso.

## Cosas a NO hacer

- **No aplicar una migración autogenerada sin leerla.** Los modelos no coinciden 1:1 con las
  migraciones escritas a mano (`Text` vs `AutoString`, nombres de constraints), y autogenerate
  propone borrar el `UNIQUE` de `user.email` y cambiar columnas `TEXT` a `AutoString`. Quitá esas
  operaciones del archivo generado.
- No reutilizar `doc_key` después de modificar el .docx fuera del editor: ONLYOFFICE sirve su
  versión cacheada. Generá una nueva con `_nueva_clave()`.
- No modificar un escrito con `estado == "finalizado"` (archivo ni fila): es inmutable por diseño.
- No escribir el archivo del escrito directo: usar `_almacenar` (verifica magic bytes `PK\x03\x04`
  y escribe atómico temp+rename).
- No relajar las validaciones de `routers/onlyoffice_webhook.py` (firma, JWT, `operation`) para
  "hacer andar" un callback: el problema casi siempre es de URLs o de secreto distinto.
- No commitear `.env`, `backend/.env` ni `frontend/.env.local`. `ONLYOFFICE_JWT_SECRET` debe tener
  ≥32 caracteres (lo validan `make check-env` y el cliente) y ser el mismo en backend y onlyoffice.
- No correr `make limpiar` / `docker compose down -v` sin querer: borra DB, uploads, escritos y
  caché de ONLYOFFICE.
- No convertir `guardar` en bloqueante ni correr el backend con lógica que dependa de memoria de
  proceso: la confirmación del forcesave llega por otro request y se coordina vía DB.
- No confiar en la sección "Observabilidad y audit" del README: `observability.py`, `audit.py`,
  la tabla `auditlog` y `/admin/audit` todavía no existen en el código.
