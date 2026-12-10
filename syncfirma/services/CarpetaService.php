<?php

/*
 *  Desarrollado por el Departamento de Sistemas del Ministerio Público
 *  Poder Judicial de Río Negro
 */

namespace app\modules\syncfirma\services;

use Yii;
use yii\base\Object;
use app\modules\syncfirma\models\Carpeta;
use app\helpers\UUIDHelper;

/**
 * Service for managing Carpeta (signing session) operations
 * Uses cache-based storage for temporary signing sessions
 *
 */
class CarpetaService extends Object
{
    const CACHE_PREFIX = 'sync_firma_carpeta_';
    const DEFAULT_EXPIRY_HOURS = 24;

    /**
     * @var \yii\caching\Cache
     */
    private $cache;

    public function init()
    {
        parent::init();
        $this->cache = Yii::$app->cache;
    }

    /**
     * Create new carpeta (signing session)
     *
     * @param array $documents Array of document data
     * @param int $userId User creating the session
     * @return Carpeta
     * @throws \Exception
     */
    public function createCarpeta($documents, $userId = null)
    {
        $carpeta = new Carpeta();
        $carpeta->id = UUIDHelper::v4();
        $carpeta->documents = $documents;
        $carpeta->status = Carpeta::STATUS_PENDING;
        $carpeta->created_at = time();
        $carpeta->expires_at = time() + (self::DEFAULT_EXPIRY_HOURS * 3600);
        $carpeta->user_id = $userId ?? Yii::$app->user->id;

        if ($this->saveCarpeta($carpeta)) {
            Yii::info("Created carpeta: " . $carpeta->id . " with " . count($documents) . " documents");
            return $carpeta;
        }

        throw new \Exception("Failed to create carpeta");
    }

    /**
     * Get carpeta by ID
     *
     * @param string $carpetaId
     * @return Carpeta|null
     */
    public function getCarpeta($carpetaId)
    {
        $cacheKey = self::CACHE_PREFIX . $carpetaId;
        $data = $this->cache->get($cacheKey);

        if ($data === false) {
            return null;
        }

        $carpeta = new Carpeta();
        $carpeta->fromArray($data);

        // Check if expired
        if ($carpeta->isExpired()) {
            $carpeta->status = Carpeta::STATUS_EXPIRED;
            $this->saveCarpeta($carpeta);
        }

        return $carpeta;
    }

    /**
     * Save carpeta to cache
     *
     * @param Carpeta $carpeta
     * @return bool
     */
    public function saveCarpeta($carpeta)
    {
        $cacheKey = self::CACHE_PREFIX . $carpeta->id;
        $duration = $carpeta->expires_at - time();

        if ($duration <= 0) {
            // Already expired, save with minimal duration to allow retrieval
            return $this->cache->set($cacheKey, $carpeta->toArray(), 60);
        }

        return $this->cache->set($cacheKey, $carpeta->toArray(), $duration);
    }

    /**
     * Update carpeta status
     *
     * @param string $carpetaId
     * @param string $status
     * @return bool
     */
    public function updateStatus($carpetaId, $status)
    {
        $carpeta = $this->getCarpeta($carpetaId);
        if (!$carpeta) {
            return false;
        }

        $carpeta->status = $status;
        return $this->saveCarpeta($carpeta);
    }

    /**
     * Delete carpeta from cache
     *
     * @param string $carpetaId
     * @return bool
     */
    public function deleteCarpeta($carpetaId)
    {
        $cacheKey = self::CACHE_PREFIX . $carpetaId;
        return $this->cache->delete($cacheKey);
    }

    /**
     * Get documents for signing (load PDFs on-demand from disk)
     *
     * @param string $carpetaId
     * @return array
     */
    public function getDocumentsForSigning($carpetaId)
    {
        $carpeta = $this->getCarpeta($carpetaId);
        if (!$carpeta || $carpeta->status !== Carpeta::STATUS_PENDING) {
            return [];
        }

        $documents = [];
        foreach ($carpeta->documents as $doc) {
            // Load PDF from disk using multimedia_id
            $archivosPath = Yii::getAlias("@archivos");
            $filePath = $archivosPath . DIRECTORY_SEPARATOR . $doc['multimedia_id'];
            
            if (file_exists($filePath)) {
                $pdfContent = file_get_contents($filePath);
                $pdfBase64 = base64_encode($pdfContent);
                
                $documents[] = [
                    'id' => $doc['id'],
                    'arch' => $pdfBase64  // Generate base64 on-demand
                ];
            } else {
                Yii::warning('PDF file not found for multimedia_id: ' . $doc['multimedia_id']);
            }
        }

        return $documents;
    }

    /**
     * Validate carpeta exists and is in correct status for operation
     *
     * @param string $carpetaId
     * @param string $expectedStatus
     * @return bool
     */
    public function validateCarpeta($carpetaId, $expectedStatus = Carpeta::STATUS_PENDING)
    {
        $carpeta = $this->getCarpeta($carpetaId);

        if (!$carpeta) {
            Yii::warning("Carpeta not found: " . $carpetaId);
            return false;
        }

        if ($carpeta->isExpired()) {
            Yii::warning("Carpeta expired: " . $carpetaId);
            return false;
        }

        if ($carpeta->status !== $expectedStatus) {
            Yii::warning("Carpeta status mismatch. Expected: " . $expectedStatus . ", Got: " . $carpeta->status);
            return false;
        }

        return true;
    }

    /**
     * Revoke carpeta token
     * Prevents further API calls with the token
     *
     * @param string $carpetaId Carpeta UUID
     * @return bool Success
     */
    public function revokeToken($carpetaId)
    {
        $carpeta = $this->getCarpeta($carpetaId);

        if (!$carpeta) {
            return false;
        }

        $carpeta->revokeToken();

        return $this->saveCarpeta($carpeta);
    }

    /**
     * Update certificate information
     *
     * @param string $carpetaId Carpeta UUID
     * @param array $certInfo Certificate information (cn, serial, issuer, fingerprint)
     * @return bool Success
     */
    public function updateCertificateInfo($carpetaId, $certInfo)
    {
        $carpeta = $this->getCarpeta($carpetaId);

        if (!$carpeta) {
            return false;
        }

        $carpeta->certificate_cn = $certInfo['cn'] ?? null;
        $carpeta->certificate_serial = $certInfo['serial'] ?? null;
        $carpeta->certificate_issuer = $certInfo['issuer'] ?? null;
        $carpeta->certificate_fingerprint = $certInfo['fingerprint'] ?? null;

        return $this->saveCarpeta($carpeta);
    }

}