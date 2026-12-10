# Firma digital de PDF: el circuito completo

Este documento explica cómo se firma digitalmente un escrito: qué piezas intervienen (navegador,
backend, ONLYOFFICE, firmador de escritorio), qué archivos tiene cada una, qué hace cada archivo
y en qué orden pasa todo. También explica de dónde sale cada decisión: el módulo Yii original
(`syncfirma/`) y lo que se averiguó del firmador "PJRN Firma Digital".

Índice:

1. Vista general (las 4 piezas)
2. Flujo de trabajo paso a paso
3. El archivo `.cp-sign` y el token de firma
4. Archivos del backend, uno por uno
5. Archivos del frontend, uno por uno
6. El firmador en la PC del usuario (archivos y configuración)
7. Datos: tablas y archivos en disco
8. API: contratos de `/firma/*` y `/sync-firma/*`
9. Estados y transiciones
10. Seguridad: qué se valida y dónde
11. Configuración
12. Cómo probarlo y diagnosticar problemas
13. El original en Yii y qué cambió
14. Pendientes

---

## 1. Vista general

```
 ┌──────────────────────── PC del usuario ─────────────────────────┐
 │                                                                  │
 │  Navegador (Next.js, /firma)          PJRN Firma Digital (Java)  │
 │  ───────────────────────────          ─────────────────────────  │
 │  elige escritos, crea la carpeta      abre el .cp-sign, valida   │
 │  baja firma-<uuid>.cp-sign ──(SO)──▶  el token, firma con el     │
 │  consulta el estado cada 3 s          certificado (token USB)    │
 │                                                                  │
 └───────────┬───────────────────────────────────┬──────────────────┘
             │ /firma/*  (login JWT)             │ /sync-firma/*  (token de la carpeta)
             ▼                                   ▼
 ┌──────────────────────────── Backend FastAPI ──────────────────────┐
 │ routers/firma.py (pantalla)        routers/sync_firma.py (firmador)│
 │            └──────────── firma/service.py ─────────────┘           │
 │                 firma/tokens.py   firma/limite.py                  │
 │  Postgres: carpeta_firma, carpeta_firma_documento, firma_escrito,  │
 │            firma_limite        Disco: ESCRITOS_DIR/{id}/...        │
 └───────────────────────────────┬────────────────────────────────────┘
                                 │ converter (una vez por escrito)
                                 ▼
                         ONLYOFFICE Docs (.docx → .pdf)
```

| Pieza | Qué hace | Habla con |
|---|---|---|
| **Navegador** (`/firma`) | El usuario elige escritos finalizados y crea una *carpeta* (sesión de firma). Baja el `.cp-sign` y muestra el avance. | Backend `/firma/*`, con el JWT de login. |
| **Backend** | Arma la carpeta, genera los PDF, emite el token de firma, entrega los PDF al firmador, recibe los firmados y los guarda. | ONLYOFFICE (converter), Postgres, disco. |
| **ONLYOFFICE** | Convierte el `.docx` finalizado a PDF. Una sola vez por escrito. | Lo llama el backend. |
| **Firmador PJRN** | App de escritorio con acceso al certificado del usuario (token USB / PKCS#11). Baja los PDF, los firma localmente y los sube. | Backend `/sync-firma/*`, con el token de la carpeta. |

**Idea clave:** el navegador nunca toca el certificado y el firmador nunca usa el login del
usuario. Se coordinan por la **carpeta** (UUID), y el firmador se autentica con un **token
propio de esa carpeta**, que le llega adentro del archivo `.cp-sign`.

---

## 2. Flujo de trabajo paso a paso

```
Navegador                         Backend                                 Firmador PJRN
   │ 1. POST /firma/carpetas         │                                        │
   │    {escrito_ids:[…]} ──────────▶│ 2. valida escritos                     │
   │                                 │ 3. genera PDF con ONLYOFFICE (si falta)│
   │                                 │ 4. crea carpeta + documentos           │
   │                                 │ 5. emite token RS256, guarda su hash   │
   │◀── carpeta + token + .cp-sign ──│ 6. EscritoEvento "Enviado a firmar"    │
   │ 7. descarga firma-<uuid>.cp-sign│                                        │
   │    el SO lo abre con el firmador ─────────────────────────────────────▶ │ 8. valida el JWT
   │                                 │                                        │    (kid, iss, aud, exp)
   │ 9. GET /firma/carpetas/{id}     │◀── 10. POST /recuperar-a-firmar ───────│ Bearer <token>
   │    cada 3 s (pendiente)         │──── {data:[{id, arch, nombre}]} ──────▶│
   │                                 │                                        │ 11. el usuario elige
   │                                 │                                        │     certificado + PIN,
   │                                 │                                        │     firma cada PDF
   │                                 │◀── 12. POST /guardar-firmados ─────────│ + X-Certificate-*
   │                                 │ 13. valida y guarda cada PDF,          │
   │                                 │     FirmaEscrito + EscritoEvento,      │
   │                                 │     carpeta → completada               │
   │                                 │◀── 14. POST /finalice-firma ───────────│
   │                                 │ 15. token revocado                     │
   │ 16. ve "Completada", toast,     │                                        │
   │     baja el PDF firmado         │                                        │
```

Detalle de cada paso (archivo y función que lo hace):

1. **Elegir y crear.** En `frontend/src/app/firma/page.tsx` el usuario marca escritos y aprieta
   **Firmar N escritos** → `firmaApi.crearCarpeta()` (`lib/firma.ts`) → `POST /firma/carpetas`.
2. **Validar.** `routers/firma.py::crear_carpeta` → `firma/service.py::crear_carpeta`: quita
   repetidos, máximo 50, cada escrito tiene que existir, ser del usuario (si no, 404),
   estar `finalizado` (si no, 409) y no estar en otra carpeta pendiente sin vencer
   (`_en_carpeta_activa`, 409).
3. **PDF.** `service.asegurar_pdf`: si no existe `ESCRITOS_DIR/{id}/escrito.pdf`, lo pide al
   converter de ONLYOFFICE (`OnlyOfficeClient.convertir`), verifica que empiece con `%PDF-` y lo
   escribe atómico. Se hace para **todos** los escritos **antes** de escribir en la DB: si uno
   falla no queda una carpeta a medias.
4. **Carpeta.** Se crea `CarpetaFirma` (estado `pendiente`, vence en `FIRMA_CARPETA_HORAS`) y
   un `CarpetaFirmaDocumento` por escrito (estado `pendiente`).
5. **Token.** `tokens.emitir(user_id, carpeta_id, vence, user.name)` firma el JWT (RS256 con
   la clave privada, ver sección 3). En la carpeta se guarda **solo** el SHA-256 del token
   (`token_hash`) y su `jti`. Queda en `auditlog` la acción `firma.carpeta.created`.
6. **Log del escrito.** Cada escrito recibe un `EscritoEvento` "Enviado a firmar (carpeta xxxx)".
   La respuesta (`CarpetaCreadaOut`) trae la carpeta, el token, `api_url`, `archivo_firma` (el
   contenido del `.cp-sign`) y `archivo_nombre`.
7. **Descarga.** `page.tsx` abre el diálogo (`components/firma/carpeta-dialog.tsx`) y llama a
   `descargarArchivoFirma()` (`lib/firma.ts`), que arma un Blob `application/x-pjrn-sign` y lo
   baja como `firma-<uuid>.cp-sign`. El sistema operativo lo abre con el firmador por la
   asociación de archivos que registró su instalador (sección 6). El botón **Abrir firmador** lo
   vuelve a bajar.
8. **El firmador valida el archivo** (sin hablar con nadie): JSON con `version: 3`, JWT con
   `kid` que tenga embebido, firma RS256 válida, `iss` de confianza, `aud =
   firmadigital-desktop`, `uuid` válido, no vencido. Toma `api_base_url` del token.
9. **Polling.** Mientras la carpeta está `pendiente`, el diálogo consulta
   `GET /firma/carpetas/{id}` cada 3 s (TanStack Query, `refetchInterval`).
10. **Bajar PDFs.** El firmador hace `POST {api_base_url}/recuperar-a-firmar` con
    `Authorization: Bearer <request_token>` y `{"Carpeta":{"id":"<uuid>"}}`.
    `routers/sync_firma.py`: rate limit por IP (`limite.limitar_por_ip`) →
    `identidad_firma` (`tokens.validar`) → `service.validar_acceso` (4 capas, sección 10) →
    `service.documentos_para_firmar`: por cada documento manda el **PDF vigente** (el último
    firmado si ya tenía firmas, si no el base) en base64, con `nombre_archivo`.
11. **Firma local.** El usuario elige el certificado y pone el PIN en el firmador. El backend
    no participa.
12. **Subir firmados.** `POST /guardar-firmados` con
    `{"Carpeta":{"id","pdfs":[{"id":"<escrito_id>","arch":"<base64>"}]}}` y los headers
    `X-Certificate-CN`, `-Serial`, `-Issuer`, `-Fingerprint`.
13. **Guardar.** `service.guardar_firmados` procesa **cada PDF por separado**
    (`_decodificar_pdf` + `_guardar_documento`): base64 válido, tamaño ≤ `FIRMA_MAX_MB`,
    empieza con `%PDF-`, contiene `/ByteRange`, pertenece a la carpeta y no se firmó ya en esta
    carpeta. Si está bien: escribe `ESCRITOS_DIR/{id}/firmas/<fecha>-<hex>.pdf`, crea
    `FirmaEscrito` (SHA-256, tamaño, certificado), marca el documento `firmado` y deja un
    `EscritoEvento` "Firmado digitalmente (CN=…)". Si falla: documento `error` con el motivo.
    Si se guardó al menos uno, la carpeta pasa a `completada`. Responde **400 solo si fallaron
    todos**.
14. **Cerrar.** `POST /finalice-firma` → `service.finalizar`: carpeta `completada` y
    `token_revocado = true`. El token ya no sirve para nada.
15. **Ver el resultado.** El diálogo detecta el cambio de `pendiente` a otro estado: muestra un
    toast "Firma terminada: N de M documentos" e invalida `["firma-escritos"]` y
    `["firma-carpetas"]`. En la tabla el escrito aparece *Firmado* y el botón **PDF firmado**
    baja el último firmado (`GET /firma/escritos/{id}/pdf`).

**Firmas sucesivas.** Si un escrito ya tiene firma, la siguiente carpeta le manda al firmador
el último PDF firmado (`pdf_vigente`), así las firmas se acumulan en el mismo PDF (firma
incremental). Cada firma es una fila más en `firma_escrito`; la de mayor `id` es la vigente.

**Reabrir una carpeta.** Desde la pestaña *Sesiones de firma* se puede volver a abrir el
diálogo. El token no se guarda (solo su hash), así que el diálogo ofrece **Generar token**:
`POST /firma/carpetas/{id}/token` → `service.reemitir_token` emite uno nuevo, cambia el hash
(el anterior deja de servir) y devuelve también un `.cp-sign` nuevo.

**Cancelar.** **Cancelar carpeta** → `POST /firma/carpetas/{id}/cancelar`: estado `cancelada`
y token revocado. Los escritos quedan libres para otra carpeta.

**Vencimiento.** No hay un proceso que corra solo: cuando alguien consulta una carpeta
`pendiente` vencida, `actualizar_vencimiento` la marca `expirada` (como `getCarpeta` en Yii).

---

## 3. El archivo `.cp-sign` y el token de firma

### Contenido del archivo (formato v3)

```json
{"version": 3, "request_token": "<JWT>"}
```

`firma/tokens.py::archivo_firma(token)` arma el contenido y `nombre_archivo(carpeta_id)` el
nombre `firma-<uuid>.cp-sign` (la extensión sale de `FIRMA_ARCHIVO_EXTENSION`).

### El `request_token` (JWT RS256)

Header: `{"alg": "RS256", "kid": "prod-2026-03", "typ": "JWT"}`.

| Claim | Valor | Quién lo usa |
|---|---|---|
| `uuid` | UUID de la carpeta | Firmador (lo exige y lo manda en `Carpeta.id`), backend (`validar_acceso`). |
| `sub` | id del usuario dueño | Backend: tiene que ser el dueño de la carpeta. |
| `jti` | UUID aleatorio | Auditoría (`carpeta.token_jti`). |
| `iat` / `exp` | emisión / vencimiento de la carpeta | Firmador y backend. |
| `user_display` | `user.name` | Lo muestra el firmador. |
| `iss` | `FIRMA_RSA_EMISOR` (`firma-backend-prod`) | Firmador: tiene que estar en `jwt.trusted.issuers`. Backend: lo verifica. |
| `aud` | `firmadigital-desktop` (fijo) | Firmador y backend. |
| `api_base_url` | `FIRMA_API_URL` + `/sync-firma` | Firmador: le agrega `/recuperar-a-firmar`, etc. |

Se firma con la **clave privada** `FIRMA_RSA_CLAVE_PRIVADA`. El firmador lo verifica con la
**clave pública** que trae embebida (`keys/<kid>.pem` dentro de la app). Por eso solo sirve la
clave privada que forma par con esa pública: cualquier otra clave, o un token HS256, el
firmador lo rechaza. El mismo token viaja después como `Authorization: Bearer` en cada llamado
a `/sync-firma/*`.

### Modo HS256 (sin clave RSA)

Si `FIRMA_RSA_CLAVE_PRIVADA` está vacía, se emiten tokens HS256 como en el módulo Yii: claims
`sub`, `carpeta_id`, `jti`, `iat`, `exp`, `iss = FIRMA_API_URL`, `aud = "syncfirma"`. Se firman
con `FIRMA_JWT_SECRET` o, si está vacío, con una clave derivada de `JWT_SECRET` por HMAC
(`"syncfirma-v1"`): un token de login nunca sirve como token de firma ni al revés. En este modo
no hay `.cp-sign` (`archivo_firma = null`); el diálogo muestra carpeta, URL y token para copiar.
**El firmador PJRN 1.2+ no acepta este modo**: sirve para pruebas con `curl` o para otro
firmador.

### Formatos viejos (por qué no se usan)

| Formato | Dónde aparecía | Estado en el firmador 1.2.1 |
|---|---|---|
| v2: `{"version":2, "uuid", "token", "created_at", "expires_at", "user_display", "carpeta_name"}` con token HS256 | `FirmarArchivoWidgetAction.php` de Choique | **Rechazado** (exige `version == 3` para `*.cp-sign`). |
| Texto `uuid:<uuid>` o `<base64 url>:<uuid>` en un `.sign` | versiones anteriores | Usa un token fijo de `config.properties` ("token estático"), deprecado por Choique en 2025. No se implementa. |

---

## 4. Archivos del backend, uno por uno

### `backend/app/firma/tokens.py` — tokens y archivo `.cp-sign`

Port de `JwtService.php` + `JwtIdentity.php`, más el formato v3.

| Función | Qué hace |
|---|---|
| `modo_rsa()` | `True` si hay `FIRMA_RSA_CLAVE_PRIVADA`. |
| `_claves_rsa(ruta)` | Lee el `.pem` y deriva la pública. Cacheada (`lru_cache`). Error claro si no se puede leer. |
| `api_base_url()` | `FIRMA_API_URL` sin `/` final + `/sync-firma`. |
| `archivo_firma(token)` / `nombre_archivo(id)` | Contenido y nombre del `.cp-sign`. |
| `emitir(user_id, carpeta_id, vence, user_display)` | Crea el JWT (RS256 o HS256 según el modo). Devuelve `TokenEmitido(token, jti, hash)`. Falla si `vence` no es futuro. |
| `validar(token)` | Lee el `alg` del header y **cada rama verifica con su propia clave y solo su algoritmo**: RS256 solo con la clave pública configurada (y solo si `modo_rsa()`), con `aud` e `iss`; HS256 solo con el secreto. Exige `sub` numérico y, en RS256, `uuid`. Devuelve `IdentidadFirma` o lanza `TokenFirmaError` con el mensaje para el cliente. |
| `hash_token(token)` | SHA-256 hex (lo que se guarda en la carpeta). |
| `_secreto()` | Secreto HS256: `FIRMA_JWT_SECRET` o derivado de `JWT_SECRET`. |

`IdentidadFirma` (`user_id`, `carpeta_id`, `jti`, `token`, `claims`) es "quién llama" al API
del firmador; en RS256 `carpeta_id` se toma del claim `uuid`.

### `backend/app/firma/service.py` — la lógica

Port de `CarpetaService.php`, `models/Carpeta.php` y las acciones de `ApiController.php`.

**Constantes:** estados de carpeta (`PENDIENTE`, `COMPLETADA`, `CANCELADA`, `EXPIRADA`) y su
traducción al inglés para el firmador (`ESTADOS_SYNC`); estados de documento (`DOC_PENDIENTE`,
`DOC_FIRMADO`, `DOC_ERROR`); `MAX_DOCUMENTOS = 50`; `MAGIC_PDF = b"%PDF-"`.

**Excepciones de dominio** (los routers las traducen): `NoEncontradoError` → 404,
`ConflictoError` → 409, `ProhibidoError` → 403.

**Archivos:**

| Función | Qué hace |
|---|---|
| `ruta_pdf_base(escrito)` | `ESCRITOS_DIR/{id}/escrito.pdf`. |
| `ruta_firma(firma)` | `ESCRITOS_DIR/{id}/firmas/<archivo>`. |
| `_escribir_atomico(destino, bytes)` | Escribe en un `.tmp` y hace `rename`. |
| `asegurar_pdf(client, escrito)` | Devuelve el PDF base; si no existe lo genera con ONLYOFFICE y valida `%PDF-`. |
| `ultima_firma(session, escrito_id)` | Última `FirmaEscrito` (mayor `id`). |
| `pdf_vigente(session, escrito)` | El último firmado si existe en disco, si no el base. |

**Carpetas (lado web):**

| Función | Qué hace |
|---|---|
| `crear_carpeta(session, client, user, ids)` | Pasos 2 a 6 del flujo. Devuelve `CarpetaCreada(carpeta, token)`. |
| `reemitir_token(session, carpeta)` | Solo carpetas pendientes: token nuevo, hash nuevo, `token_revocado = false`, audita `firma.token.reissued`. |
| `cancelar(session, carpeta)` | Solo pendientes: `cancelada` + token revocado. |
| `obtener_carpeta` / `actualizar_vencimiento` / `_vencida` | Busca por UUID y marca `expirada` si venció. |
| `carpeta_propia(session, id, user)` | 404 si no existe o es de otro. |
| `_en_carpeta_activa(session, escrito_id)` | Carpeta pendiente sin vencer que ya contiene al escrito. |

**API del firmador:**

| Función | Qué hace |
|---|---|
| `validar_acceso(session, identidad, carpeta_id)` | Las capas de seguridad de la sección 10. |
| `documentos_para_firmar(session, carpeta)` | `[{id, arch, nombre_archivo}]` con el PDF vigente en base64. Vacío si la carpeta no está pendiente. Omite documentos sin PDF en disco. Audita `firma.documentos.downloaded`. |
| `_nombre_pdf(base)` | Nombre seguro (sin `/`) a partir de la referencia del escrito. |
| `Certificado` | Datos de los headers `X-Certificate-*`; `texto()` arma "CN=…, serie …" para el log. |
| `_decodificar_pdf(arch)` | base64 → bytes, con las validaciones de tamaño, `%PDF-` y `/ByteRange`. |
| `_guardar_documento(...)` | Escribe el PDF firmado, crea `FirmaEscrito`, marca el documento `firmado`, audita `firma.documento.signed` y deja el `EscritoEvento`. |
| `guardar_firmados(session, carpeta, pdfs, cert)` | Paso 13. Guarda el certificado en la carpeta si vino la huella, procesa cada PDF, devuelve `(cuerpo, status)`. El cuerpo mantiene la forma de Yii (`success`, `processed_count`, `total_count`, `documents`, `errors`, `carpeta_id`, `carpeta_status`, y `auto_transition` con `skipped: true` por `_sin_transicion`). |
| `finalizar(session, carpeta)` | Paso 14. |

**Consultas para la pantalla:** `documentos_de`, `carpetas_de` (últimas 50), `firmas_de`,
`nombre_pdf(escrito, firmado)` (nombre de la descarga).

### `backend/app/firma/limite.py` — rate limit

Port de `RateLimitIdentity.php`: 10 pedidos cada 60 s por IP (configurable).

- `consumir(clave)`: un solo `INSERT … ON CONFLICT DO UPDATE … RETURNING` en `firma_limite`
  que reinicia la ventana si venció o suma 1. Es atómico aunque haya varios workers.
- `clave_ip(ip)`: `"ip:" + md5(ip)`.
- `limitar_por_ip`: dependencia FastAPI aplicada a **todo** `/sync-firma`. Agrega
  `X-Rate-Limit-Limit/Remaining/Reset` o corta con 429 + `Retry-After`.

Un circuito normal del firmador usa 3 pedidos (`recuperar`, `guardar`, `finalice`).

### `backend/app/routers/sync_firma.py` — API del firmador (`/sync-firma/*`)

Port de `ApiController.php`. Mismas rutas y cuerpos que Yii.

| Pieza | Qué hace |
|---|---|
| `router` | Prefijo `/sync-firma`, dependencia `limitar_por_ip` en todas las rutas. |
| `identidad_firma(request)` | Equivale a `HttpBearerAuth`: exige `Authorization: Bearer`, llama a `tokens.validar` (401 si falla) y registra el usuario en el contexto de auditoría (`registrar_usuario`). |
| `_cuerpo`, `_anidar`, `_a_listas` | Aceptan JSON o formulario estilo PHP (`Carpeta[pdfs][0][arch]=…`) y lo convierten al mismo dict. |
| `_carpeta_del_cuerpo` | Exige `Carpeta.id` (400 si falta). |
| `_validar` | Llama a `service.validar_acceso` y traduce las excepciones a 404/403. |
| `POST /crear-carpeta` | Con el **login** de la app (compatibilidad con Yii); devuelve también el token. |
| `POST /recuperar-a-firmar` | Paso 10. |
| `POST /guardar-firmados` | Paso 12-13. Lee los `X-Certificate-*`. |
| `POST /finalice-firma` | Paso 14. Responde 200 sin cuerpo. |

### `backend/app/routers/firma.py` — API de la pantalla (`/firma/*`)

Endpoints en la sección 8. Schemas Pydantic: `EscritoFirmaOut`, `FirmaOut`,
`DocumentoCarpetaOut`, `CarpetaOut`, `CarpetaIn`, `TokenOut` (`token`, `api_url`,
`url_firmador`, `archivo_firma`, `archivo_nombre`) y `CarpetaCreadaOut`.

- `_token_out(carpeta, token)` arma la parte "para el firmador" de la respuesta: el
  `.cp-sign` si está el modo RSA y `url_firmador` si hay `FIRMA_CLIENTE_URL`.
- `_carpeta_out` agrega a cada documento la referencia y el asunto del escrito.
- `_carpeta` y `_escrito_propio`: ownership con 404 para lo ajeno, como en escritos.

### `backend/app/models.py` — modelos

| Modelo (tabla) | Qué representa |
|---|---|
| `CarpetaFirma` (`carpeta_firma`) | La sesión de firma: UUID, dueño, estado, `created_at`/`updated_at`/`expires_at`, `token_hash`, `token_jti`, `token_revocado` y los cuatro datos del certificado que informó el firmador. |
| `CarpetaFirmaDocumento` (`carpeta_firma_documento`) | Un escrito dentro de la carpeta: estado (`pendiente`/`firmado`/`error`), motivo del error, fecha de firma. Único por (carpeta, escrito). |
| `FirmaEscrito` (`firma_escrito`) | Un PDF firmado: escrito, carpeta y usuario de origen, nombre del archivo, SHA-256, tamaño y certificado. |
| `FirmaLimite` (`firma_limite`) | La ventana del rate limit (clave, inicio, cantidad). |

### `backend/migrations/versions/017_firma.py`

Crea las cuatro tablas, escrita a mano. FKs: `CASCADE` desde usuario/escrito/carpeta;
`SET NULL` en `firma_escrito.carpeta_id` y `firma_escrito.user_id` (la firma no se pierde si se
borra la carpeta o el usuario).

### Otros archivos del backend

| Archivo | Qué tiene de firma |
|---|---|
| `backend/app/config.py` | Las settings `FIRMA_*` (sección 11). |
| `backend/app/main.py` | Registra `firma.router` y `sync_firma.router`. |
| `backend/app/audit/` | `audit(...)` graba las acciones `firma.*` en `auditlog`; `registrar_usuario` cuelga el usuario del token del `AuditEntry` del request. |
| `backend/app/onlyoffice/client.py` | `convertir()` (docx → pdf) que usa `asegurar_pdf`. |
| `backend/app/onlyoffice/service.py` | `ruta_archivo(escrito)` (dónde está el `.docx`) y `registrar_evento` (los `EscritoEvento`). |
| `backend/secrets/prod-2026-03-private.pem` | La clave privada RS256. Ignorada por git (`.gitignore`), permisos 600. Se ve en el contenedor como `/app/secrets/…` porque `./backend` está montado en `/app`. |
| `backend/.env` / `.env.example` | Valores `FIRMA_*` (el `.example` los tiene comentados). |
| `backend/tests/test_firma.py` | Ver abajo. |

### `backend/tests/test_firma.py`

ONLYOFFICE se reemplaza por un `ConvertidorFalso` que devuelve un PDF mínimo. El fixture
autouse `modo` corre **cada test dos veces**: `hs256` (sin clave) y `rs256` (con una clave RSA
**generada en el momento**, `clave_rsa`; los tests nunca usan la clave real). `_sin_limite`
sube el rate limit y borra a mano las filas de `firma_limite` (upsert de Core, no las limpia
`_limpiar_db`).

Cubre: flujo completo con éxito parcial y certificado, firmas sucesivas sobre el último PDF,
formulario estilo PHP, borradores rechazados, escritos ajenos (404) y en carpeta pendiente
(409), lista vacía (422), tokens ausentes o de login (401), de otra carpeta u otro usuario
(403), reemitido, carpetas canceladas y vencidas (404), fallo total (400), falta de PDFs (400),
rate limit y 429. Del `.cp-sign`: contenido v3, header y claims que valida el firmador, el
token sirve como Bearer, `nombre_archivo`; RS256 con otra clave, otro `iss`, otra `aud` o sin
`uuid` → 401; RS256 sin clave configurada → rechazado; y **confusión de algoritmo** (HS256
firmado con la clave pública como secreto) → rechazado.

```bash
docker compose exec backend uv run pytest tests/test_firma.py
```

---

## 5. Archivos del frontend, uno por uno

### `frontend/src/lib/firma.ts`

- Tipos: `EscritoFirma`, `FirmaEscrito`, `DocumentoCarpeta`, `CarpetaFirma`, `TokenFirma`
  (`token`, `api_url`, `url_firmador`, `archivo_firma`, `archivo_nombre`), `CarpetaCreada`,
  y los estados.
- `firmaApi`: `escritos`, `firmas`, `carpetas`, `carpeta`, `crearCarpeta`, `reemitirToken`,
  `cancelar` (con `apiGet`/`apiPost` de `lib/api.ts`) y `descargarPdf` (fetch + blob, porque
  la descarga exige el token de login).
- `descargarArchivoFirma(t)`: arma el Blob `application/x-pjrn-sign` con `archivo_firma` y lo
  baja como `archivo_nombre`. No hace nada si el backend no mandó archivo.
- `ETIQUETA_CARPETA` / `ETIQUETA_DOCUMENTO`: textos en español de cada estado.

### `frontend/src/app/firma/page.tsx` — pantalla **Firma digital**

- Pestaña *Escritos*: `DataTable` de escritos finalizados con buscador y filtro *Todos / Sin
  firmar / Firmados / Esperando al firmador*. Tiene casillas (individual y "todos" sobre lo
  filtrado; los que ya están en una carpeta pendiente no se pueden elegir), el estado de firma
  con el CN del último firmante y el botón **PDF firmado**.
- **Firmar N escritos** → mutation `crearCarpeta`; al terminar abre el diálogo con el token y
  **baja el `.cp-sign` solo** (`descargarArchivoFirma`).
- Pestaña *Sesiones de firma*: historial de carpetas (estado, avance, certificado, **Ver**).

### `frontend/src/components/firma/carpeta-dialog.tsx` — diálogo de la sesión

- Consulta `["firma-carpeta", id]` cada 3 s mientras está `pendiente`.
- Pendiente: muestra carpeta, URL del servidor y token abreviado (cada uno con copiar). Si hay
  `archivo_firma` ofrece **Abrir firmador** (vuelve a bajar el `.cp-sign`); si no, y hay
  `url_firmador`, un link. Siempre ofrece **Copiar todo** (JSON con api, carpeta y token).
- Reabierta (sin token en memoria): **Generar token** → reemite y trae un `.cp-sign` nuevo.
- Lista cada documento con estado y error, y el certificado usado.
- Al salir de `pendiente`: toast e invalidación de `["firma-escritos"]` y `["firma-carpetas"]`.
- **Cancelar carpeta**. Exporta `BadgeCarpeta` para la tabla de sesiones.

### Navegación

`components/app-sidebar.tsx` (ítem *Firma digital* en *Trámite*),
`components/app-breadcrumbs.tsx` (miga `/firma`) y `components/busqueda-rapida.tsx` (Ctrl+K:
"firmar", "pdf", "certificado", "token").

---

## 6. El firmador en la PC del usuario

Lo que sigue es lo que se observó en "PJRN Firma Digital" **1.2.1** instalado en Linux. Viene
de sus scripts de instalación y de inspeccionar la app; no hay documentación oficial.

### Instalación y asociación de archivos

| Archivo | Qué hace |
|---|---|
| `~/pjrn-firma-linux-bootstrap/` (o donde se haya descomprimido) | Paquete de instalación. No moverlo después de registrar. |
| `install_or_update.sh` | Baja el manifest (`FIRMA_MANIFEST_URL` de `launcher-config.ini`), instala la versión en `~/.pjrn-firma/releases/<versión>` y la apunta con `~/.pjrn-firma/current`. Abre la app pasándole el archivo. Tiene modo offline y rollback. |
| `register-linux.sh` | Registra el tipo MIME y la app en el escritorio. |
| `firma-launcher.sh` | Lo que ejecuta el doble clic. Loguea en `~/.pjrn-firma/launcher.log` y llama a `install_or_update.sh`. |
| `launcher-config.ini` | URL del manifest de actualizaciones y frecuencia de chequeo. |
| `~/.local/share/mime/packages/pjrn-firma-digital.xml` | Tipo `application/x-pjrn-sign` para `*.cp-sign`, `*.cc-sign` y `*.*-sign`. |
| `~/.local/share/applications/pjrn-firma-digital.desktop` | `Exec=…/firma-launcher.sh %F`, `MimeType=application/x-pjrn-sign`. |

En Windows y macOS la asociación la hace su propio instalador. El backend no depende del SO:
solo entrega el archivo.

### Configuración y datos del firmador

`~/FirmaConfigMP/config.properties`. Las claves que importan para este circuito:

| Clave | Valor actual | Para qué |
|---|---|---|
| `jwt.trusted.key.ids` | `prod-2026-03` | `kid` aceptados. Cada uno necesita su `keys/<kid>.pem` **dentro** de la app: no se pueden agregar claves por configuración. |
| `jwt.trusted.issuers` | `firma-backend-prod` | `iss` aceptados. |
| `variants.list`, `variant.penal.extension` | `penal`, `.cp-sign` | La extensión elige la variante (`.cp-sign` penal, `.cc-sign` civil, `.oi-sign` OITEL). |
| `variant.penal.baseUrl`, `sign.api.base.url` | URLs de Choique | Solo para los formatos viejos: con v3 manda el `api_base_url` del token. |
| `auth.token`, `sign.api.bearer.token` | vacíos | Tokens estáticos de los formatos viejos. No se usan. |

Otros: `~/FirmaConfigMP/logs/pjrn-firma.log.0` (log de la app), `~/FirmaConfigMP/history/`
(historial de firmas).

### Qué hace la app con el `.cp-sign`

1. `SignFileProcessor.parseSignFileContent`: si la extensión es de una variante (`*-sign`),
   el contenido tiene que ser JSON y tiene que haber emisores de confianza configurados.
2. `parseV3`: exige `version == 3` y `request_token`.
3. `JwtVerifier.verifyAndExtract`: RS256 con la clave del `kid`, `iss` de confianza,
   `aud = firmadigital-desktop`, `uuid` presente, no vencido. Extrae `uuid`, `user_display`,
   `exp` y `api_base_url`.
4. `requireSelfContained`: `exp > 0`, `uuid` con formato UUID, `api_base_url` http/https sin
   credenciales, query ni fragmento.
5. `SignFileApiClient`: `POST` JSON a `api_base_url` + `/recuperar-a-firmar`,
   `/guardar-firmados` y `/finalice-firma`, con `authorization: Bearer <request_token>`,
   cuerpo `{"Carpeta": {"id", "pdfs": [{"id", "arch", "nombre_archivo"}]}}` y los
   `X-Certificate-*` al subir. No sigue redirecciones. 401 y 403 los muestra como error de
   autenticación o de autorización.

---

## 7. Datos: tablas y archivos en disco

### Postgres

```
user ──< carpeta_firma ──< carpeta_firma_documento >── escrito
                │                                        │
                └──────────────< firma_escrito >─────────┘
firma_limite (independiente)
```

- `carpeta_firma.token_hash`: SHA-256 del **único** token válido. El token en sí no se guarda.
- `carpeta_firma_documento`: `UNIQUE (carpeta_id, escrito_id)`.
- `firma_escrito`: una fila por PDF firmado; nunca se pisa.
- `auditlog`: acciones `firma.carpeta.created`, `firma.token.reissued`,
  `firma.carpeta.cancelled`, `firma.documentos.downloaded`, `firma.certificado.received`,
  `firma.documento.signed`, `firma.firmados.saved`, `firma.carpeta.finalized`.
- `escritoevento`: "Enviado a firmar (carpeta …)" y "Firmado digitalmente (CN=…)".

### Disco (`ESCRITOS_DIR`, volumen `backend_escritos`)

```
ESCRITOS_DIR/{escrito_id}/
├── <docx del escrito>             (de escritos; la firma no lo toca)
├── escrito.pdf                    PDF base, generado una vez con ONLYOFFICE
└── firmas/
    ├── 20261210094512-a1b2c3d4.pdf   primera firma
    └── 20261211101003-e5f6a7b8.pdf   segunda firma (incremental sobre la anterior)
```

**El escrito finalizado es inmutable:** firmar no toca su fila ni su `.docx`. Solo se le
agregan `EscritoEvento`.

---

## 8. API

### `/firma/*` — pantalla (usuario logueado)

| Método y ruta | Qué hace |
|---|---|
| `GET /firma/escritos` | Escritos finalizados del usuario: cantidad de firmas, fecha y CN de la última, carpeta pendiente que lo contiene. |
| `GET /firma/escritos/{id}/firmas` | Historial de firmas del escrito. |
| `GET /firma/escritos/{id}/pdf` | Último PDF firmado; con `?original=true`, el base. |
| `GET /firma/carpetas` | Últimas 50 carpetas del usuario. |
| `POST /firma/carpetas` | `{"escrito_ids": [...]}` (1 a 50) → carpeta + `token`, `api_url`, `url_firmador`, `archivo_firma`, `archivo_nombre`. 404 escrito ajeno; 409 no finalizado, ya en carpeta pendiente o falló el PDF. |
| `GET /firma/carpetas/{id}` | Estado de la carpeta y sus documentos. |
| `POST /firma/carpetas/{id}/token` | Reemite el token (y el `.cp-sign`). Solo pendientes. |
| `POST /firma/carpetas/{id}/cancelar` | Cancela y revoca. Solo pendientes. |

Lo ajeno devuelve 404, como en escritos.

### `/sync-firma/*` — firmador (token de la carpeta)

| Método y ruta | Auth | Cuerpo | Respuesta |
|---|---|---|---|
| `POST /crear-carpeta` | login de la app | `{"escrito_ids": [1,2]}` | `{success, carpeta_id, expires_at, document_count, token}` |
| `POST /recuperar-a-firmar` | Bearer token de firma | `{"Carpeta": {"id": "<uuid>"}}` | `{"data": [{"id", "arch", "nombre_archivo"}]}` (vacío si no está pendiente) |
| `POST /guardar-firmados` | Bearer + `X-Certificate-CN/-Serial/-Issuer/-Fingerprint` | `{"Carpeta": {"id", "pdfs": [{"id", "arch"}]}}` | `{success, processed_count, total_count, documents, errors, carpeta_id, carpeta_status}`; 400 solo si fallaron todos |
| `POST /finalice-firma` | Bearer | `{"Carpeta": {"id": "<uuid>"}}` | 200 sin cuerpo |

El cuerpo puede ser JSON o formulario estilo PHP. Errores: `{"detail": "mensaje"}`. Códigos:
400 cuerpo inválido, 401 token ausente/inválido/vencido, 403 token de otro usuario o carpeta,
reemplazado o revocado, 404 carpeta inexistente/vencida/cancelada, 429 rate limit. Todas las
respuestas traen `X-Rate-Limit-*`.

---

## 9. Estados y transiciones

**Carpeta** (`carpeta_firma.estado`; al firmador se le informa en inglés):

```
                 guardar-firmados (≥1 ok)
 pendiente ─────────────────────────────────▶ completada ──finalice-firma──▶ completada
    │  │                                                                    + token revocado
    │  └── vence (se marca al consultarla) ──▶ expirada
    └───── cancelar desde la web ───────────▶ cancelada (+ token revocado)
```

| Estado | Al firmador | Etiqueta en la UI |
|---|---|---|
| `pendiente` | `pending` | Esperando firma |
| `completada` | `completed` | Completada |
| `cancelada` | `expired` (para el firmador ya no existe) | Cancelada |
| `expirada` | `expired` | Vencida |

**Documento** (`carpeta_firma_documento.estado`): `pendiente` → `firmado` o `error` (con
motivo). Un documento `firmado` no se puede volver a subir en la misma carpeta.

---

## 10. Seguridad: qué se valida y dónde

**Al abrir el archivo (firmador):** firma RS256 con la clave embebida del `kid`, `iss`, `aud`,
`exp`, `uuid`, `api_base_url` bien formada.

**En cada llamado a `/sync-firma/*` (backend):**

| # | Control | Dónde | Si falla |
|---|---|---|---|
| 0 | Rate limit por IP | `limite.limitar_por_ip` | 429 |
| 1 | Bearer presente; JWT válido (firma, `exp`, `aud`, y en RS256 `iss` y `uuid`); el algoritmo solo se valida con su propia clave | `sync_firma.identidad_firma` → `tokens.validar` | 401 |
| 2 | La carpeta existe y no está vencida/cancelada | `service.validar_acceso` | 404 |
| 3 | `sub` = dueño de la carpeta | idem | 403 |
| 4 | El `uuid`/`carpeta_id` del token = carpeta pedida | idem | 403 |
| 5 | SHA-256 del token = `token_hash` (último emitido) | idem | 403 |
| 6 | Token no revocado | idem | 403 |
| 7 | Cada PDF: base64, tamaño, `%PDF-`, `/ByteRange`, de la carpeta, no repetido | `service._decodificar_pdf` / `guardar_firmados` | error en ese documento |

**La clave privada.** `backend/secrets/prod-2026-03-private.pem` forma par con la clave
pública que trae el firmador, así que **cualquier firmador PJRN instalado acepta los tokens que
firme**. Tratarla como secreto de producción: no commitearla (está en `.gitignore`, igual que
`*-private.pem` y `*.cp-sign`), no copiarla a otros entornos y no loguearla. A mediano plazo
conviene pedir un `kid` propio para este sistema (requiere una versión del firmador que traiga
su `.pem`).

**El `.cp-sign` es una credencial** mientras la carpeta está pendiente: con él se pueden bajar
los PDF de la carpeta. Vence con la carpeta y muere al finalizar, cancelar o reemitir.

**Lo que NO se verifica:** la firma criptográfica del PDF subido (ver Pendientes). Los datos
del certificado son los que *declara* el firmador en los headers.

---

## 11. Configuración

En `backend/.env` (o `environment` del servicio `backend`). Tras cambiarla:
`docker compose restart backend`.

| Variable | Default | Para qué |
|---|---|---|
| `FIRMA_RSA_CLAVE_PRIVADA` | `""` | Ruta al `.pem` (`./secrets/prod-2026-03-private.pem`, relativa a `/app`). Vacía = modo HS256, sin `.cp-sign`. |
| `FIRMA_RSA_KID` | `prod-2026-03` | `kid` del header; tiene que estar en `jwt.trusted.key.ids` del firmador. |
| `FIRMA_RSA_EMISOR` | `firma-backend-prod` | `iss`; tiene que estar en `jwt.trusted.issuers`. |
| `FIRMA_ARCHIVO_EXTENSION` | `.cp-sign` | Extensión (= variante del firmador). |
| `FIRMA_API_URL` | `http://localhost:8000` | URL del backend **tal como la ve la PC del usuario**. Con ella se arma `api_base_url`. En Docker no puede ser `http://backend:8000`. |
| `FIRMA_CARPETA_HORAS` | `24` | Vigencia de la carpeta y del token. |
| `FIRMA_MAX_MB` | `20` | Tamaño máximo de cada PDF firmado. |
| `FIRMA_LIMITE_PEDIDOS` / `FIRMA_LIMITE_VENTANA_SEG` | `10` / `60` | Rate limit por IP de `/sync-firma`. |
| `FIRMA_EXIGIR_FIRMA_PDF` | `true` | Rechazar PDFs subidos sin `/ByteRange`. |
| `FIRMA_JWT_SECRET` | `""` | Solo modo HS256. Vacío = derivado de `JWT_SECRET`. |
| `FIRMA_JWT_LEEWAY` | `0` | Tolerancia de reloj (s) al validar. |
| `FIRMA_CLIENTE_URL` | `""` | Solo para otro firmador que se abra con un link (`…?api={api}&carpeta={carpeta_id}&token={token}`). Con el `.cp-sign` no se usa. |

---

## 12. Cómo probarlo y diagnosticar problemas

### Prueba con el firmador real

1. Stack arriba (`make up`), migración aplicada (`make migrate`, incluye `017_firma`).
2. Finalizar al menos un escrito y entrar a **Firma digital** (`/firma`).
3. Elegir escritos → **Firmar**. Se baja `firma-<uuid>.cp-sign`. Abrirlo con doble clic (en
   Chrome conviene marcar "Abrir siempre archivos de este tipo").
4. En el firmador: elegir el certificado, poner el PIN y firmar.
5. El diálogo pasa solo a *Completada*. El escrito aparece *Firmado* y se baja el PDF.

### Prueba sin firmador (`curl`)

Con el token del diálogo ("Copiar todo") y un PDF con `/ByteRange`:

```bash
API=http://localhost:8000/sync-firma; C=<carpeta_id>; T=<token>
curl -s -X POST $API/recuperar-a-firmar -H "Authorization: Bearer $T" \
     -H 'Content-Type: application/json' -d "{\"Carpeta\":{\"id\":\"$C\"}}" | head -c 300
B64=$(base64 -w0 firmado.pdf)
curl -s -X POST $API/guardar-firmados -H "Authorization: Bearer $T" \
     -H 'Content-Type: application/json' -H 'X-Certificate-CN: PEREZ Juan' \
     -H 'X-Certificate-Fingerprint: ab:cd' \
     -d "{\"Carpeta\":{\"id\":\"$C\",\"pdfs\":[{\"id\":\"<escrito_id>\",\"arch\":\"$B64\"}]}}"
curl -s -X POST $API/finalice-firma -H "Authorization: Bearer $T" \
     -H 'Content-Type: application/json' -d "{\"Carpeta\":{\"id\":\"$C\"}}"
```

### Mirar adentro de un `.cp-sign`

```bash
python3 -c "import json,sys,base64;t=json.load(open(sys.argv[1]))['request_token'];\
h,p,_=t.split('.');d=lambda s:json.loads(base64.urlsafe_b64decode(s+'='*(-len(s)%4)));\
print(d(h));print(d(p))" firma-<uuid>.cp-sign
```

### Problemas frecuentes

| Síntoma | Causa probable | Dónde mirar |
|---|---|---|
| No se baja ningún archivo | Backend sin `FIRMA_RSA_CLAVE_PRIVADA` (la respuesta trae `archivo_firma: null`) | `backend/.env`, `docker compose restart backend` |
| El doble clic no abre nada | Asociación de archivos no registrada | `xdg-mime query default application/x-pjrn-sign` → `pjrn-firma-digital.desktop`; si no, `./register-linux.sh` |
| Se abre el firmador y rechaza el archivo | `kid`/`iss` que no tiene, clave que no forma par, archivo vencido o versión ≠ 3 | `~/FirmaConfigMP/logs/pjrn-firma.log.0`; decodificar el `.cp-sign` |
| El firmador no puede conectarse | `FIRMA_API_URL` no alcanzable desde la PC (p. ej. `localhost` en otra máquina, o `backend:8000`) | Claim `api_base_url` del token |
| 401 en `/sync-firma` | Token vencido, de otro modo (RS256 sin clave en el backend) o mal firmado | Respuesta `detail` |
| 403 | Token reemitido (vale el último), revocado (carpeta finalizada o cancelada) o de otro usuario | Estado de la carpeta |
| 404 | Carpeta vencida, cancelada o inexistente | `/firma` → *Sesiones de firma* |
| 429 | Más de 10 pedidos por minuto desde la misma IP | Esperar `Retry-After` |
| Documento en *Error* | El PDF subido no pasó las validaciones (motivo en el diálogo) | `carpeta_firma_documento.error` |
| 409 al crear la carpeta | Escrito no finalizado, ya en carpeta pendiente o ONLYOFFICE no generó el PDF | `make estado` (conectividad backend → onlyoffice) |

Log del lanzador: `~/.pjrn-firma/launcher.log`. Auditoría del lado del backend: `auditlog`
(`firma.*`) y `auditcurl`.

---

## 13. El original en Yii y qué cambió

### Archivos del módulo `syncfirma/` (Yii2)

| Archivo PHP | Qué hacía | Equivalente acá |
|---|---|---|
| `Module.php` | Respuestas JSON, sin sesión, identidad por JWT, CORS `*`, preflight `OPTIONS`. | `routers/sync_firma.py` (sin CORS abierto: el firmador no es un navegador). |
| `controllers/ApiController.php` | Los 4 endpoints, `HttpBearerAuth`, rate limit, validación token ↔ carpeta, certificado, auditoría, deprecación de tokens estáticos. | `routers/sync_firma.py` + `service.validar_acceso` / `guardar_firmados` / `finalizar`. |
| `services/CarpetaService.php` | Carpeta en caché de Yii (24 h), estados, revocación, certificado, PDFs en base64. | `firma/service.py` + tablas `carpeta_firma*`. |
| `services/JwtService.php` | JWT HS256 con *leeway* y modo test sin firma. | `firma/tokens.py` (sin modo test). |
| `components/JwtIdentity.php` | Identidad desde los claims. | `tokens.IdentidadFirma`. |
| `models/Carpeta.php` | Modelo de la sesión. | `CarpetaFirma` + `CarpetaFirmaDocumento`. |
| `models/RateLimitIdentity.php` | 10 pedidos / 60 s por IP en caché. | `firma/limite.py` + `firma_limite`. |
| `models/User.php` | Usuario con `JWT_SYNCFIRMA_SECRET`. | `FIRMA_JWT_SECRET` (modo HS256). |
| `FirmarArchivoWidgetAction.php` (fuera del módulo) | Creaba la carpeta y devolvía un `.cp-sign` **v2** con token HS256. | `crear_carpeta` + `.cp-sign` **v3** RS256 (el firmador actual ya no acepta v2). |

### Equivalencias de dominio

| Yii2 | Acá |
|---|---|
| `LegajoActo` (lo que se firma) | `Escrito` **finalizado** |
| `Multimedia` (PDF en `@archivos`) | PDF generado del `.docx` con ONLYOFFICE |
| Carpeta en caché | Tablas (`carpeta_firma`, `carpeta_firma_documento`) |
| `SignedDocumentService` (reemplaza el multimedia) | Fila nueva en `firma_escrito` + archivo en `firmas/` |
| `legajo_acto_ids` | `escrito_ids` |
| `pending/completed/expired` | `pendiente/completada/cancelada/expirada` |
| `Yii::info(..., 'signing-audit')` | `audit(...)` → `auditlog` + `EscritoEvento` |

**¿Por qué en la DB y no en caché?** No hay Redis, y la confirmación del firmador puede caer en
otro worker: no puede depender de la memoria del proceso. Además queda historial.

### Lo que no se portó (a propósito)

- **Modo test con JWT sin firma** (`allow_unsigned_jwt`): es un agujero si se activa por error.
- **Tokens estáticos**: se rechazan siempre (401).
- **CORS `*`**: el firmador de escritorio no lo necesita.
- **Transición de workflow del `LegajoActo`** tras firmar (`auto_authorize_after_signing`):
  acá no hay workflow. La respuesta mantiene `auto_transition` con `skipped: true`.
- **Estado `signing`**: el original lo define pero no lo usa.

### Diferencias que el firmador puede notar

- Errores `{"detail": "…"}` en vez de `{name, message, code, status}` de Yii.
- `crear-carpeta` recibe `escrito_ids` en vez de `legajo_acto_ids` (el firmador no lo usa).

---

## 14. Pendientes

- **Verificación criptográfica del PDF subido** (integridad, certificado vigente, cadena hasta
  una AC de confianza, que el firmante sea el usuario). Hoy solo se controla `/ByteRange` y se
  guardan los datos del certificado que declara el firmador ("modo monitor" de Yii). Haría
  falta algo como `pyHanko`.
- **`kid` propio** para este sistema, en vez de la clave de `firma-backend-prod`.
- **Limpieza** de carpetas vencidas y de `firma_limite` (no se borran solas). Si crecen, un
  comando `make` periódico.
- **Pantalla de firmas en el detalle del escrito** (`/escritos/[id]`): hoy el historial está en
  `GET /firma/escritos/{id}/firmas` y los eventos ya salen en su log.
- **`FIRMA_API_URL` para otros usuarios**: con `localhost` solo anda desde esta PC.
