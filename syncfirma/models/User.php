<?php

namespace app\modules\syncfirma\models;

use \app\modules\usuarios\models\SegUsuario;
use Yii;

class User extends SegUsuario {
    use \msheng\JWT\UserTrait;

    protected static function getSecretKey()
    {
        return Yii::$app->params['JWT_SYNCFIRMA_SECRET'] ?? parent::getSecretKey();
    }

    protected static function getJwtExpire()
    {
        return Yii::$app->params['JWT_SYNCFIRMA_EXPIRE'] ?? parent::getJwtExpire();
    }
}
