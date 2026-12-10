<?php

/*
 *  Desarrollado por el Departamento de Sistemas del Ministerio Público
 *  Poder Judicial de Río Negro
 */

namespace app\modules\syncfirma\models;

use yii\base\Object;

/**
 * Model for Carpeta (signing session)
 * Represents a temporary signing session stored in cache
 *
 */
class Carpeta extends Object
{
    // Status constants
    const STATUS_PENDING = 'pending';
    const STATUS_SIGNING = 'signing';
    const STATUS_COMPLETED = 'completed';
    const STATUS_EXPIRED = 'expired';

    /**
     * @var string Unique carpeta ID (UUID)
     */
    public $id;

    /**
     * @var array Documents to be signed
     */
    public $documents = [];

    /**
     * @var string Current status
     */
    public $status = self::STATUS_PENDING;

    /**
     * @var int Creation timestamp
     */
    public $created_at;

    /**
     * @var int Expiry timestamp
     */
    public $expires_at;

    /**
     * @var int User ID who created the carpeta
     */
    public $user_id;

    /**
     * @var string SHA256 hash of issued JWT token
     */
    public $token_hash;

    /**
     * @var string JWT ID (JTI claim) for audit trail
     */
    public $token_jti;

    /**
     * @var bool Token revocation flag
     */
    public $token_revoked = false;

    /**
     * @var string Certificate Common Name (CN) - populated after signing
     */
    public $certificate_cn;

    /**
     * @var string Certificate serial number - populated after signing
     */
    public $certificate_serial;

    /**
     * @var string Certificate issuer DN - populated after signing
     */
    public $certificate_issuer;

    /**
     * @var string Certificate SHA256 fingerprint - populated after signing
     */
    public $certificate_fingerprint;

    /**
     * Get document by ID
     * @param string $documentId
     * @return array|null
     */
    public function getDocument($documentId)
    {
        foreach ($this->documents as $document) {
            if (isset($document['id']) && $document['id'] == $documentId) {
                return $document;
            }
        }
        return null;
    }

    /**
     * Check if carpeta has expired
     * @return bool
     */
    public function isExpired()
    {
        return time() > $this->expires_at;
    }

    /**
     * Get all document IDs
     * @return array
     */
    public function getDocumentIds()
    {
        $ids = [];
        foreach ($this->documents as $document) {
            if (isset($document['id'])) {
                $ids[] = $document['id'];
            }
        }
        return $ids;
    }

    /**
     * Add document to carpeta
     * @param array $document
     */
    public function addDocument($document)
    {
        $this->documents[] = $document;
    }

    /**
     * Remove document from carpeta
     * @param string $documentId
     * @return bool True if removed, false if not found
     */
    public function removeDocument($documentId)
    {
        foreach ($this->documents as $index => $document) {
            if (isset($document['id']) && $document['id'] == $documentId) {
                unset($this->documents[$index]);
                $this->documents = array_values($this->documents); // Reindex
                return true;
            }
        }
        return false;
    }

    /**
     * Get document count
     * @return int
     */
    public function getDocumentCount()
    {
        return count($this->documents);
    }

    /**
     * Convert to array for storage
     * @return array
     */
    public function toArray()
    {
        return [
            'id' => $this->id,
            'documents' => $this->documents,
            'status' => $this->status,
            'created_at' => $this->created_at,
            'expires_at' => $this->expires_at,
            'user_id' => $this->user_id,
            'token_hash' => $this->token_hash,
            'token_jti' => $this->token_jti,
            'token_revoked' => $this->token_revoked,
            'certificate_cn' => $this->certificate_cn,
            'certificate_serial' => $this->certificate_serial,
            'certificate_issuer' => $this->certificate_issuer,
            'certificate_fingerprint' => $this->certificate_fingerprint
        ];
    }

    /**
     * Load from array
     * @param array $data
     */
    public function fromArray($data)
    {
        $this->id = $data['id'] ?? null;
        $this->documents = $data['documents'] ?? [];
        $this->status = $data['status'] ?? self::STATUS_PENDING;
        $this->created_at = $data['created_at'] ?? time();
        $this->expires_at = $data['expires_at'] ?? time() + 86400; // 24 hours default
        $this->user_id = $data['user_id'] ?? null;
        $this->token_hash = $data['token_hash'] ?? null;
        $this->token_jti = $data['token_jti'] ?? null;
        $this->token_revoked = $data['token_revoked'] ?? false;
        $this->certificate_cn = $data['certificate_cn'] ?? null;
        $this->certificate_serial = $data['certificate_serial'] ?? null;
        $this->certificate_issuer = $data['certificate_issuer'] ?? null;
        $this->certificate_fingerprint = $data['certificate_fingerprint'] ?? null;
    }

    /**
     * Check if status is valid
     * @param string $status
     * @return bool
     */
    public static function isValidStatus($status)
    {
        return in_array($status, [
            self::STATUS_PENDING,
            self::STATUS_SIGNING,
            self::STATUS_COMPLETED,
            self::STATUS_EXPIRED
        ]);
    }

    /**
     * Get all available statuses
     * @return array
     */
    public static function getStatuses()
    {
        return [
            self::STATUS_PENDING => 'Pending',
            self::STATUS_SIGNING => 'Signing',
            self::STATUS_COMPLETED => 'Completed',
            self::STATUS_EXPIRED => 'Expired'
        ];
    }

    /**
     * Check if carpeta can be signed
     * @return bool
     */
    public function canBeSigned()
    {
        return $this->status === self::STATUS_PENDING && !$this->isExpired();
    }

    /**
     * Mark as signing
     */
    public function markAsSigning()
    {
        if ($this->canBeSigned()) {
            $this->status = self::STATUS_SIGNING;
        }
    }

    /**
     * Mark as completed
     */
    public function markAsCompleted()
    {
        if ($this->status === self::STATUS_SIGNING) {
            $this->status = self::STATUS_COMPLETED;
        }
    }

    /**
     * Mark as expired
     */
    public function markAsExpired()
    {
        $this->status = self::STATUS_EXPIRED;
    }

    /**
     * Get remaining time until expiry in seconds
     * @return int
     */
    public function getRemainingTime()
    {
        return max(0, $this->expires_at - time());
    }

    /**
     * Extend expiry time
     * @param int $additionalSeconds
     */
    public function extendExpiry($additionalSeconds = 3600)
    {
        $this->expires_at += $additionalSeconds;
    }

    /**
     * Check if token has been revoked
     * @return bool
     */
    public function isTokenRevoked()
    {
        return (bool) $this->token_revoked;
    }

    /**
     * Revoke the current token
     * This prevents further API calls with the token
     */
    public function revokeToken()
    {
        $this->token_revoked = true;
    }

    /**
     * Check if certificate information is available
     * @return bool
     */
    public function hasCertificateInfo()
    {
        return !empty($this->certificate_fingerprint);
    }
}