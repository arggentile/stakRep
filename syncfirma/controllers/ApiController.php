<?php

/*
 *  Desarrollado por el Departamento de Sistemas del Ministerio Público
 *  Poder Judicial de Río Negro
 */

namespace app\modules\syncfirma\controllers;

use Yii;
use yii\helpers\VarDumper;
use yii\rest\Controller;
use yii\web\Response;
use yii\web\BadRequestHttpException;
use yii\web\NotFoundHttpException;
use yii\filters\VerbFilter;
use yii\filters\Cors;
use yii\filters\auth\HttpBearerAuth;
use yii\filters\RateLimiter;
use yii\web\ForbiddenHttpException;
use app\modules\syncfirma\services\CarpetaService;
use app\modules\syncfirma\models\Carpeta;
use app\modules\syncfirma\models\RateLimitIdentity;
use app\modules\syncfirma\components\JwtIdentity;
use app\components\firma\SignedDocumentService;
use app\modules\legajos\models\LegajoActo;
use app\modules\multimedia\models\Multimedia;
use app\helpers\UUIDHelper;

/**
 * Controlador API para Firma Síncrona
 * Implementa los endpoints del flujo de firma síncrona
 *
 */
class ApiController extends Controller
{
    /**
     * @var CarpetaService
     */
    private $carpetaService;

    /**
     * @var SignedDocumentService
     */
    private $signedDocumentService;

    public function init()
    {
        parent::init();
        $this->carpetaService = new CarpetaService();
        $this->signedDocumentService = new SignedDocumentService();
    }

    /**
     * Detect if the current request is using a static token
     *
     * Static tokens are short strings without JWT structure (no dots).
     * Dynamic tokens are JWTs with structure: header.payload.signature
     *
     * @return bool True if static token is being used
     */
    private function isStaticToken()
    {
        $authHeader = Yii::$app->request->headers->get('Authorization');

        if (!$authHeader) {
            return false;
        }

        // Extract token from "Bearer [token]"
        $token = str_replace('Bearer ', '', $authHeader);

        // JWT tokens have 3 parts separated by dots: xxx.yyy.zzz
        // Static tokens are shorter and have no dots
        $hasJwtStructure = substr_count($token, '.') === 2;
        $isLongToken = strlen($token) > 50; // JWTs are typically 150+ characters

        return !$hasJwtStructure || !$isLongToken;
    }

    /**
     * Check static token deprecation status and enforce cutoff
     *
     * Logs warnings when static tokens are used.
     * Rejects static tokens after cutoff date.
     *
     * @throws ForbiddenHttpException if static token used after cutoff
     */
    private function checkStaticTokenDeprecation()
    {
        if (!$this->isStaticToken()) {
            // Dynamic JWT token - all good
            return;
        }

        // Static token detected
        $config = Yii::$app->params['syncfirma'] ?? [];
        $cutoffDate = isset($config['static_token_cutoff_date']) ? $config['static_token_cutoff_date'] : null;
        $enableWarning = isset($config['static_token_warning']) ? $config['static_token_warning'] : true;

        $clientIp = Yii::$app->request->userIP;
        $userAgent = Yii::$app->request->userAgent;

        // Log deprecation warning (if enabled)
        if ($enableWarning) {
            Yii::warning([
                'message' => 'Static bearer token used (deprecated)',
                'client_ip' => $clientIp,
                'user_agent' => $userAgent,
                'cutoff_date' => $cutoffDate,
            ], 'static-token-deprecation');
        }

        // Check if cutoff date has passed
        if ($cutoffDate && strtotime($cutoffDate) < time()) {
            Yii::error([
                'message' => 'Static token rejected - cutoff date passed',
                'client_ip' => $clientIp,
                'cutoff_date' => $cutoffDate,
            ], 'static-token-deprecation');

            throw new ForbiddenHttpException(
                'Static bearer tokens are no longer accepted. ' .
                'Please update your signing application to the latest version. ' .
                'Contact support for assistance.'
            );
        }
    }

    /**
     * Validate JWT token and carpeta access
     *
     * Multi-layer validation:
     * 1. JWT signature and expiry (handled by HttpBearerAuth)
     * 2. JWT user matches carpeta owner
     * 3. Token hash matches (prevents replay attacks)
     * 4. Token not revoked
     *
     * @param string $carpetaId Carpeta UUID
     * @return Carpeta Validated carpeta
     * @throws NotFoundHttpException if carpeta not found or expired
     * @throws ForbiddenHttpException if token validation fails
     */
    private function validateTokenAndCarpeta($carpetaId)
    {
        // 1. Get authenticated user from JWT (HttpBearerAuth handles signature/expiry)
        $jwtUser = Yii::$app->user->identity;

        if (!$jwtUser instanceof JwtIdentity) {
            Yii::error("User identity is not JwtIdentity", 'api-validation');
            throw new ForbiddenHttpException('Invalid authentication');
        }

        $jwtClaims = $jwtUser->getJwtClaims();

        // 2. Get carpeta
        $carpeta = $this->carpetaService->getCarpeta($carpetaId);

        if (!$carpeta || $carpeta->isExpired() || $carpeta->status === Carpeta::STATUS_EXPIRED) {
            Yii::warning("Carpeta not found or expired: {$carpetaId}", 'api-validation');
            throw new NotFoundHttpException('Signing session not found or expired');
        }

        // 3. Verify JWT user matches carpeta owner
        if ((string) $jwtClaims->sub !== (string) $carpeta->user_id) {
            Yii::warning(
                "Token user mismatch - JWT: {$jwtClaims->sub}, Carpeta: {$carpeta->user_id}, Carpeta ID: {$carpetaId}",
                'api-validation'
            );
            throw new ForbiddenHttpException('Token does not belong to signing session owner');
        }

        // 4. Verify token hash (prevents replay with different token)
        $currentTokenHash = hash('sha256', $jwtUser->getAccessToken());

        if ($carpeta->token_hash && $carpeta->token_hash !== $currentTokenHash) {
            Yii::warning(
                "Token hash mismatch for carpeta {$carpetaId} - Expected: {$carpeta->token_hash}, Got: {$currentTokenHash}",
                'api-validation'
            );
            throw new ForbiddenHttpException('Invalid or revoked session token');
        }

        // 5. Check explicit revocation
        if ($carpeta->isTokenRevoked()) {
            Yii::warning("Revoked token used for carpeta {$carpetaId}", 'api-validation');
            throw new ForbiddenHttpException('Session token has been revoked');
        }

        // All validations passed
        $jtiValue = isset($jwtClaims->jti) ? $jwtClaims->jti : 'N/A';
        Yii::info(
            "Token validated successfully - Carpeta: {$carpetaId}, User: {$carpeta->user_id}, JTI: {$jtiValue}",
            'api-validation'
        );

        return $carpeta;
    }

    /**
     * Before action hook
     * Check static token deprecation before processing any action
     *
     * @param mixed $action
     * @return bool
     */
    public function beforeAction($action)
    {
        if (!parent::beforeAction($action)) {
            return false;
        }

        // Check static token deprecation
        $this->checkStaticTokenDeprecation();

        return true;
    }

    /**
     * @inheritdoc
     */
    public function behaviors()
    {
        $behaviors = parent::behaviors();

        // Remover autenticador CompositeAuth vacío del padre
        unset($behaviors['authenticator']);

        // CORS debe ir primero para manejar preflight OPTIONS
        $behaviors['corsFilter'] = [
            'class' => Cors::className(),
            'cors' => [
                'Origin' => ['*'],
                'Access-Control-Request-Method' => ['GET', 'POST', 'PUT', 'DELETE', 'HEAD', 'OPTIONS'],
                'Access-Control-Request-Headers' => ['*'],
                'Access-Control-Allow-Credentials' => null,
                'Access-Control-Max-Age' => 86400,
                'Access-Control-Expose-Headers' => [],
            ],
        ];

        $behaviors['contentNegotiator']['formats']['application/json'] = Response::FORMAT_JSON;

        // Agregar autenticación JWT Bearer (DESPUÉS de CORS)
        // Esto requiere header Authorization: Bearer <token>
        $behaviors['authenticator'] = [
            'class' => HttpBearerAuth::className(),
            'except' => ['options'],  // Omitir autenticación para preflight CORS
        ];

        // Rate limiting: enable only if RateLimitInterface is available in this Yii build
        if (interface_exists('yii\\web\\RateLimitInterface')) {
            $behaviors['rateLimiter'] = [
                'class' => RateLimiter::className(),
                'enableRateLimitHeaders' => true, // Send X-Rate-Limit-* headers
                'user' => new RateLimitIdentity(Yii::$app->request->userIP),
            ];
        } else {
            Yii::warning('Rate limiting is disabled: RateLimitInterface not available in this Yii version.', 'syncfirma.rateLimiter');
        }

        $behaviors['verbFilter'] = [
            'class' => VerbFilter::className(),
            'actions' => [
                'crear-carpeta' => ['POST'],
                'recuperar-a-firmar' => ['POST'],
                'guardar-firmados' => ['POST'],
                'finalice-firma' => ['POST'],
            ],
        ];

        return $behaviors;
    }

    /**
     * Crear nueva carpeta (sesión de firma)
     * POST /sync-firma/crear-carpeta
     *
     * @return array
     * @throws BadRequestHttpException
     */
    public function actionCrearCarpeta()
    {
        $request = Yii::$app->request;
        $legajoActoIds = $request->post('legajo_acto_ids', []);

        if (empty($legajoActoIds) || !is_array($legajoActoIds)) {
            Yii::error(VarDumper::dumpAsString($request));
            throw new BadRequestHttpException('Missing or invalid legajo_acto_ids');
        }

        $documents = [];
        foreach ($legajoActoIds as $legajoActoId) {
            // Encontrar LegajoActo y su multimedia
            $legajoActo = LegajoActo::findOne($legajoActoId);
            if (!$legajoActo) {
                throw new BadRequestHttpException('LegajoActo not found: ' . $legajoActoId);
            }

            $multimedia = Multimedia::findOne($legajoActo->id_multimedia);
            if (!$multimedia) {
                throw new BadRequestHttpException('Multimedia not found for LegajoActo: ' . $legajoActoId);
            }

            // Leer archivo PDF y codificar a base64
            $archivosPath = Yii::getAlias("@archivos");
            $filePath = $archivosPath . DIRECTORY_SEPARATOR . $multimedia->id;
            
            if (!file_exists($filePath)) {
                throw new BadRequestHttpException('PDF file not found: ' . $filePath);
            }

            $pdfContent = file_get_contents($filePath);
            $pdfBase64 = base64_encode($pdfContent);

            $documents[] = [
                'id' => (string)$legajoActoId,
                'legajo_acto_id' => $legajoActoId,
                'multimedia_id' => $multimedia->id,
                'pdf_base64' => $pdfBase64,
                'descripcion' => $legajoActo->legajo->cod_legajo . ' ' . $legajoActo->descripcionActo,
            ];
        }

        try {
            $carpeta = $this->carpetaService->createCarpeta($documents, Yii::$app->user->id);
            
            Yii::info('Created carpeta for sync signing: ' . $carpeta->id);
            
            return [
                'success' => true,
                'carpeta_id' => $carpeta->id,
                'expires_at' => date('Y-m-d H:i:s', $carpeta->expires_at),
                'document_count' => count($documents)
            ];

        } catch (\Exception $e) {
            Yii::error('Error creating carpeta: ' . $e->getMessage());
            throw new BadRequestHttpException('Error creating signing session');
        }
    }

    /**
     * Obtener documentos para firmar
     * POST /sync-firma/recuperar-a-firmar
     *
     * @return array
     * @throws BadRequestHttpException
     * @throws NotFoundHttpException
     */
    public function actionRecuperarAFirmar()
    {
        $request = Yii::$app->request;
        $carpeta = $request->post('Carpeta', []);
        $carpetaId = $carpeta['id'] ?? null;

        if (empty($carpetaId)) {
            throw new BadRequestHttpException('Missing carpeta ID');
        }

        // Validate token and carpeta access
        $carpetaModel = $this->validateTokenAndCarpeta($carpetaId);

        // Log session start for audit trail
        Yii::info([
            'event' => 'download_pdfs',
            'carpeta_id' => $carpetaModel->id,
            'user_id' => $carpetaModel->user_id,
            'document_count' => count($carpetaModel->documents),
            'ip_address' => Yii::$app->request->userIP,
            'timestamp' => date('Y-m-d H:i:s'),
        ], 'signing-audit');

        $documents = $this->carpetaService->getDocumentsForSigning($carpetaId);

        return [
            'data' => $documents
        ];
    }

    /**
     * Subir documentos firmados
     * POST /sync-firma/guardar-firmados
     *
     * @return Response
     * @throws BadRequestHttpException
     * @throws NotFoundHttpException
     */
    public function actionGuardarFirmados()
    {
        $request = Yii::$app->request;
        $carpeta = $request->post('Carpeta', []);
        $carpetaId = $carpeta['id'] ?? null;
        $pdfs = $carpeta['pdfs'] ?? [];

        if (empty($carpetaId)) {
            throw new BadRequestHttpException('Missing carpeta ID');
        }

        if (empty($pdfs) || !is_array($pdfs)) {
            throw new BadRequestHttpException('Missing or invalid signed PDFs');
        }

        // Validate token and carpeta access
        $carpetaModel = $this->validateTokenAndCarpeta($carpetaId);

        // Extract certificate info from headers (Phase 2 - monitor mode)
        $certificateCN = Yii::$app->request->headers->get('X-Certificate-CN');
        $certificateSerial = Yii::$app->request->headers->get('X-Certificate-Serial');
        $certificateIssuer = Yii::$app->request->headers->get('X-Certificate-Issuer');
        $certificateFingerprint = Yii::$app->request->headers->get('X-Certificate-Fingerprint');

        // Build certificate info array
        $certInfo = [
            'certificate_cn' => $certificateCN,
            'certificate_serial' => $certificateSerial,
            'certificate_issuer' => $certificateIssuer,
            'certificate_fingerprint' => $certificateFingerprint,
        ];

        // Log certificate information for audit trail
        $this->logCertificateInfo($carpetaModel, $certInfo);

        // Store certificate info in cache
        if ($certificateFingerprint) {
            $this->carpetaService->updateCertificateInfo($carpetaId, [
                'cn' => $certificateCN,
                'serial' => $certificateSerial,
                'issuer' => $certificateIssuer,
                'fingerprint' => $certificateFingerprint,
            ]);
        } else {
            Yii::info("No certificate fingerprint provided - not storing certificate info for carpeta {$carpetaId}");
        }

        $processedCount = 0;
        $errors = [];
        $documentResults = [];

        foreach ($pdfs as $signedPdf) {
            $documentId = $signedPdf['id'] ?? null;
            $signedPdfBase64 = $signedPdf['arch'] ?? null;

            if (empty($documentId) || empty($signedPdfBase64)) {
                $errorMsg = 'Missing document ID or signed PDF data';
                $errors[] = $errorMsg;
                $this->logGuardarFirmadosAudit('syncfirma_guardar_firmados_error', [
                    'carpeta_id' => $carpetaId,
                    'document_id' => $documentId,
                    'message' => $errorMsg,
                    'pdf_payload_keys' => is_array($signedPdf) ? array_keys($signedPdf) : null,
                ], 'error');
                continue;
            }

            // Encontrar el documento original en carpeta
            $originalDoc = $carpetaModel->getDocument($documentId);
            if (!$originalDoc) {
                $errorMsg = 'Document not found in carpeta: ' . $documentId;
                $errors[] = $errorMsg;
                $documentResults[$documentId] = [
                    'status' => 'error',
                    'error' => 'Document not found in carpeta'
                ];
                Yii::error(VarDumper::dumpAsString($carpetaModel), 'syncfirma.guardar-firmados');
                $this->logGuardarFirmadosAudit('syncfirma_guardar_firmados_error', [
                    'carpeta_id' => $carpetaId,
                    'document_id' => $documentId,
                    'message' => $errorMsg,
                ], 'error');
                continue;
            }

            try {
                // Usar el SignedDocumentService unificado (misma lógica que procesamiento async)
                // Modo API: requiere usuario autenticado, sin fallbacks
                $result = $this->signedDocumentService->processSignedDocument([
                    'status' => 'success',
                    'documentId' => $documentId,
                    'signedPdfData' => $signedPdfBase64,
                    'legajoActoId' => $originalDoc['legajo_acto_id'],
                    'reqId' => Yii::$app->params['reqID'] ?? null,
                    'requireAuthentication' => true,  // API mode: strict authentication
                ]);
            } catch (\yii\web\HttpException $httpEx) {
                // Fallo de autenticación/autorización - detener solicitud completa inmediatamente
                // No continuar procesando otros documentos, propagar 401/403 al cliente
                throw $httpEx;

            } catch (\Throwable $e) {
                // Otras excepciones (procesamiento PDF, etc.) - registrar y continuar con siguiente documento
                $errorMsg = 'Exception while processing document ' . $documentId . ': ' . $e->getMessage();
                $errors[] = $errorMsg;
                $documentResults[$documentId] = [
                    'status' => 'error',
                    'error' => $e->getMessage(),
                ];
                $this->logGuardarFirmadosAudit('syncfirma_guardar_firmados_exception', [
                    'carpeta_id' => $carpetaId,
                    'document_id' => $documentId,
                    'exception' => $e->getMessage(),
                    'trace' => $e->getTraceAsString(),
                ], 'error');
                continue;
            }

            // Almacenar resultado con datos de auto-transición
            if ($result && is_array($result) && ($result['success'] ?? false)) {
                $workflow = is_array($result['workflow'] ?? null) ? $result['workflow'] : [];
                $processedCount++;
                $documentResults[$documentId] = [
                    'status' => 'success',
                    'signed_doc_saved' => true,
                    'legajo_acto_id' => $result['legajo_acto_id'] ?? null,
                    'multimedia_id' => $result['multimedia_id'] ?? null,
                    'auto_transition' => [
                        'executed' => $workflow['success'] ?? false,
                        'skipped' => $workflow['skipped'] ?? false,
                        'previous_state' => $workflow['previous_state'] ?? null,
                        'new_state' => $workflow['new_state'] ?? null,
                        'action_name' => $workflow['action_name'] ?? null,
                        'error' => $workflow['error'] ?? null,
                    ],
                    'warning' => $workflow['error'] ?? null
                ];
                Yii::info('Successfully processed signed document: ' . $documentId);
            } else {
                $errorMsg = is_array($result) ? ($result['error'] ?? 'Unknown error') : 'Processing failed';
                $errors[] = 'Failed to process signed document: ' . $documentId . ' - ' . $errorMsg;
                $documentResults[$documentId] = [
                    'status' => 'error',
                    'error' => $errorMsg
                ];
                $this->logGuardarFirmadosAudit('syncfirma_guardar_firmados_error', [
                    'carpeta_id' => $carpetaId,
                    'document_id' => $documentId,
                    'message' => $errorMsg,
                    'service_result' => $result,
                ], 'error');
            }
        }

        // Actualizar estado de carpeta
        if ($processedCount > 0) {
            $this->carpetaService->updateStatus($carpetaId, Carpeta::STATUS_COMPLETED);
        }

        Yii::info("Processed {$processedCount} signed documents from carpeta: {$carpetaId}");

        // Determinar código de estado HTTP apropiado
        // Enfoque de compromiso: 4xx solo en fallo total, 200 en éxito parcial/completo
        $hasErrors = !empty($errors);
        $hasSuccesses = $processedCount > 0;

        if ($hasErrors && !$hasSuccesses) {
            // Fallo total - mantener compatibilidad hacia atrás con clientes existentes
            Yii::$app->response->statusCode = 400;
        } else {
            // Éxito completo o parcial
            Yii::$app->response->statusCode = 200;
        }

        // Retornar respuesta detallada incluyendo datos de auto-transición
        Yii::$app->response->format = \yii\web\Response::FORMAT_JSON;

        $response = [
            'success' => $hasSuccesses, // At least one document succeeded
            'processed_count' => $processedCount,
            'total_count' => count($pdfs),
            'documents' => $documentResults,
            'errors' => !empty($errors) ? $errors : null,
            'carpeta_id' => $carpetaId,
            'carpeta_status' => $processedCount > 0 ? Carpeta::STATUS_COMPLETED : Carpeta::STATUS_PENDING
        ];

        if ($hasErrors) {
            $this->logGuardarFirmadosAudit('syncfirma_guardar_firmados_summary', [
                'carpeta_id' => $carpetaId,
                'processed_count' => $processedCount,
                'total' => count($pdfs),
                'errors' => $errors,
                'http_status' => Yii::$app->response->statusCode,
            ], 'error');
        } else {
            $this->logGuardarFirmadosAudit('syncfirma_guardar_firmados_summary', [
                'carpeta_id' => $carpetaId,
                'processed_count' => $processedCount,
                'total' => count($pdfs),
                'http_status' => Yii::$app->response->statusCode,
            ]);
        }

        return $response;
    }

    /**
     * Finalizar proceso de firma
     * POST /sync-firma/finalice-firma
     *
     * @return Response
     * @throws BadRequestHttpException
     * @throws NotFoundHttpException
     */
    public function actionFinaliceFirma()
    {
        $request = Yii::$app->request;
        $carpeta = $request->post('Carpeta', []);
        $carpetaId = $carpeta['id'] ?? null;

        if (empty($carpetaId)) {
            throw new BadRequestHttpException('Missing carpeta ID');
        }

        // Validate token and carpeta access
        $carpetaModel = $this->validateTokenAndCarpeta($carpetaId);

        // Log session finalization for audit trail
        Yii::info([
            'event' => 'finalize_session',
            'carpeta_id' => $carpetaModel->id,
            'user_id' => $carpetaModel->user_id,
            'ip_address' => Yii::$app->request->userIP,
            'timestamp' => date('Y-m-d H:i:s'),
        ], 'signing-audit');

        // Actualizar estado a completado
        $this->carpetaService->updateStatus($carpetaId, Carpeta::STATUS_COMPLETED);

        // Revoke token to prevent reuse
        $this->carpetaService->revokeToken($carpetaId);

        Yii::info('Finalized signing process for carpeta: ' . $carpetaId);

        Yii::$app->response->statusCode = 200;
        return;
    }

    /**
     * Registrar datos de guardar-firmados en log de Yii y módulo de auditoría (si está disponible)
     *
     * @param string $label Identificador usado al persistir con módulo de auditoría
     * @param array $payload Información contextual
     * @param string $level Nivel de registro ('info' o 'error')
     */
    private function logGuardarFirmadosAudit($label, array $payload, $level = 'info')
    {
        $message = VarDumper::dumpAsString($payload);
        $category = 'syncfirma.guardar-firmados';

        if ($level === 'error') {
            Yii::error($message, $category);
        } else {
            Yii::info($message, $category);
        }

        if (Yii::$app->hasModule('audit')) {
            try {
                Yii::$app->getModule('audit')->data($label, $message);
            } catch (\Throwable $auditEx) {
                Yii::warning('Unable to store audit data: ' . $auditEx->getMessage(), $category);
            }
        }
    }

    /**
     * Log certificate information to dedicated audit category
     *
     * @param Carpeta $carpeta The signing session
     * @param array $certInfo Certificate information from headers
     */
    private function logCertificateInfo($carpeta, $certInfo)
    {
        // Get username safely
        $username = 'unknown';
        if (!Yii::$app->user->isGuest && Yii::$app->user->identity) {
            $identity = Yii::$app->user->identity;
            if (isset($identity->username)) {
                $username = $identity->username;
            }
        }

        // Build structured log message
        $logData = [
            'event' => 'document_signed',
            'carpeta_id' => $carpeta->id,
            'user_id' => $carpeta->user_id,
            'username' => $username,
            'certificate_cn' => $certInfo['certificate_cn'],
            'certificate_serial' => $certInfo['certificate_serial'],
            'certificate_issuer' => $certInfo['certificate_issuer'],
            'certificate_fingerprint' => $certInfo['certificate_fingerprint'],
            'ip_address' => Yii::$app->request->userIP,
            'user_agent' => Yii::$app->request->userAgent,
            'timestamp' => date('Y-m-d H:i:s'),
        ];

        // Log to signing-audit category
        Yii::info($logData, 'signing-audit');

        // Also log summary to main application log
        if ($certInfo['certificate_cn']) {
            Yii::info(
                "Document signed - Carpeta: {$carpeta->id}, " .
                "User: {$carpeta->user_id}, " .
                "Certificate CN: {$certInfo['certificate_cn']}, " .
                "Serial: {$certInfo['certificate_serial']}, " .
                "Fingerprint: {$certInfo['certificate_fingerprint']}",
                'application'
            );
        } else {
            // Log when certificate headers are missing (legacy client or error)
            Yii::warning(
                "Document signed WITHOUT certificate headers - Carpeta: {$carpeta->id}, " .
                "User: {$carpeta->user_id}. " .
                "Client may be using outdated version.",
                'signing-audit'
            );
        }
    }

}
