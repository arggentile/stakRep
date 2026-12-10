<?php

/*
 *  Desarrollado por el Departamento de Sistemas del Ministerio Público
 *  Poder Judicial de Río Negro
 */

namespace app\modules\syncfirma;

use yii\web\Response;
use Yii;

/**
 * Synchronous Signing Module
 * Provides synchronous file signing capabilities alongside existing async system
 *
 */
class Module extends \yii\base\Module
{
    public function init()
    {
        parent::init();

        // Configure JSON response format for API endpoints
        Yii::$app->response->format = Response::FORMAT_JSON;

        // Disable session for API module
        Yii::$app->user->enableSession = false;
        Yii::$app->user->loginUrl = null;

        // Use JWT identity for bearer authentication
        Yii::$app->user->identityClass = 'app\modules\syncfirma\components\JwtIdentity';
        
        // Configure CORS headers for external signing client access
        $response = Yii::$app->getResponse();
        $response->getHeaders()->set('Access-Control-Allow-Origin', '*');
        $response->getHeaders()->set('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS');
        $response->getHeaders()->set('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-Requested-With');
        
        // Handle OPTIONS preflight requests
        if (Yii::$app->request->method === 'OPTIONS') {
            $response->statusCode = 200;
            Yii::$app->end();
        }
    }
}
