<?php

/*
 *  Desarrollado por el Departamento de Sistemas del Ministerio Público
 *  Poder Judicial de Río Negro
 */

namespace app\modules\syncfirma\models;

use yii\base\Model;
use Yii;

/**
 * Rate limit tracking for API requests
 * Uses IP-based identification for unauthenticated requests
 */
class RateLimitIdentity extends Model
{
    public $allowance;
    public $allowance_updated_at;

    private $clientIp;
    private $cacheKey;

    public function __construct($clientIp, $config = [])
    {
        $this->clientIp = $clientIp;
        $this->cacheKey = 'rate_limit_' . md5($clientIp);

        // Load from cache
        $cached = Yii::$app->cache->get($this->cacheKey);
        if ($cached) {
            $this->allowance = $cached['allowance'];
            $this->allowance_updated_at = $cached['updated_at'];
        } else {
            $this->allowance = null;
            $this->allowance_updated_at = null;
        }

        parent::__construct($config);
    }

    /**
     * Returns the rate limit configuration
     * @return array [max requests, time window in seconds]
     */
    public function getRateLimit($request, $action)
    {
        return [10, 60]; // 10 requests per 60 seconds
    }

    /**
     * Loads the current allowance
     * @return array [allowance, timestamp]
     */
    public function loadAllowance($request, $action)
    {
        return [$this->allowance, $this->allowance_updated_at];
    }

    /**
     * Saves the current allowance
     */
    public function saveAllowance($request, $action, $allowance, $timestamp)
    {
        $this->allowance = $allowance;
        $this->allowance_updated_at = $timestamp;

        // Store in cache for 2 minutes (longer than rate limit window)
        Yii::$app->cache->set(
            $this->cacheKey,
            [
                'allowance' => $allowance,
                'updated_at' => $timestamp,
            ],
            120
        );
    }
}
