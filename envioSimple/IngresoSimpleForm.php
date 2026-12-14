<?php

namespace app\modules\gestion\forms;

use Yii;
use yii\base\Model;

class IngresoSimpleForm extends Model
{

    public $id_organismo;
    public $id_tipo_escrito;
    public $id_persona_puma;
    public $pronto_despacho;
    public $descripcion;
    public $accion;
    public $id_proceso_inicial;
    public $id_transaccion;
    public $id;

    public $signed_file;
    public $archivos_adjuntos;

    public function formName()
    {
        return 'IngresoSimple';
    }

    public function rules()
    {
        return [
                [['id_organismo'], 'required', 'message' => 'Debe seleccionar un organismo'],
                [['id_tipo_escrito'], 'required', 'message' => 'Debe seleccionar un tipo de escrito'],
                [['id_persona_puma'], 'required', 'message' => 'Debe seleccionar un firmante'],
                [['accion'], 'required', 'message' => 'Debe seleccionar una acción a realizar'],
                [['file'], 'required', 'message' => 'Debe seleccionar un archivo'],
                [['id_organismo', 'id_tipo_escrito', 'id_persona_puma', 'signed_file', 'pronto_despacho', 'descripcion', 'accion', 'id_proceso_inicial', 'archivos_adjuntos', 'id_transaccion', 'id'], 'safe'],
            ];
    }

    public function attributeLabels()
    {
        return
            [
                'id_organismo' => 'Organismo',
                'id_tipo_escrito' => 'Tipo de Escrito',
                'id_persona_puma' => 'Firmante(s)',
                'pronto_despacho' => 'Pronto despacho',
                'descripcion' => 'Descripción',
                'signed_file' => 'Archivo',
                'accion' => 'Acción',
            ];
    }

}

