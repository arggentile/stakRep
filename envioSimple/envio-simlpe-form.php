<?php

use kartik\select2\Select2;
use yii\bootstrap4\ActiveForm;
use yii\bootstrap\Html;



?>
<style>
    .fieldset-inicio-expediente {
        border: 2px solid steelblue; /* Borde azul de 2px */
        border-radius: 8px; /* Esquinas redondeadas */
        padding: 20px; /* Espacio interno */
        margin: 15px; /* Espacio externo */
        font-family: sans-serif; /* Fuente genérica */
    }

    /* Estilo para la etiqueta de título */
    .legend-inicio-expediente {
        font-weight: bold; /* Texto en negrita */
        color: steelblue; /* Color azul para el texto */
        padding: 0 10px; /* Pequeño relleno alrededor del texto */
    }

    .btn-asignar-representante {
        color: #fff;
        background-color: #00bc8c;
        border-color: #00bc8c;
        box-shadow: none;
    }

    .rojo {
        /*background-color: red;
        padding: 4px;
        border-radius: 3px;
        width: 200px;
        color: white;*/
        color: red;
        font-weight: bold;
    }
    .texto-puma {
        font-size: 15px;
    }
    .bold {
        font-family: arial;
        font-weight: bold;
    }
</style>
<?php
    yii::$app->params['menu'] = 'alternativo';
    $this->params['items_menu'] = [
        [
            'label' => 'Volver',
            'icon' => 'fas fa-arrow-circle-left',
            'function' => 'F12',
            'visible' => true,
            'url' => app\models\Proceso::getUrlGestionProceso($ingresoSimpleForm->id_proceso_inicial)
        ],
    ];
?>

<div class="content">
    <div class="card card-cyan">
        <div class="card-header">
            <h3 class="card-title"><span class="bold">Ingreso Simple</span>
                <span class="texto-puma">
                    <?= !empty($modelProceso->nro_expediente_puma) ?
                        ' - Efectuará un envío a Puma al expediente: '.$modelProceso->nro_expediente_puma
                        : ''?>
                </span>
            </h3>
        </div>
        <div class="card-body">
            <div class="ingreso-simple-form">

                <?php $form = ActiveForm::begin(['id' => 'form-ingreso-simple-form', 'options' => ['data-pjax' => 1, 'class' => 'formpreventsubmit automatico',  'enctype' => 'multipart/form-data']]); ?>

                <?php if(!empty($modelProceso->nro_expediente_puma)): ?>
                    <?= $form->errorSummary($ingresoSimpleForm); ?>
                <?php endif; ?>

                <input type="hidden" id="idExpediente" value="<?= $idExpediente ?>">
                <?php
                    if (empty($ingresoSimpleForm->id)){
                        //echo $form->field($ingresoSimpleForm, 'id_transaccion')->textInput(['value' => $uuidRandom])->label(false);
                    }else{
                        //echo $form->field($ingresoSimpleForm, 'id_transaccion')->textInput([])->label(false);
                        echo $form->field($ingresoSimpleForm, 'id')->hiddenInput([])->label(false);
                    }
                //var_dump($ingresoSimpleForm->id);
                ?>
                <input type="hidden" id="idExpediente" value="<?= $idExpediente ?>">

                <div class="row">
                    <div class="col-md-12">
                        <?php if (!$codigoPuma): ?>
                            <div class="alert alert-warning"><i class="fas fa-info-circle"></i>
                                Código de legajo Puma ausente. Debe completar el código de legajo puma desde la edición del proceso para poder continuar.
                                <?= \yii\bootstrap4\Html::a('Ir al proceso', app\models\Proceso::getUrlGestionProceso($ingresoSimpleForm->id_proceso_inicial),['title' => 'Ir al Proceso']); ?>
                            </div>
                        <?php endif; ?>
                    </div>
                    <div class="col-md-6">
                        <div class="row">
                            <div class="col-md-12">
                                <fieldset class="fieldset-inicio-expediente ">
                                    <legend class="legend-inicio-expediente"> Archivo Firmado Digitalmente:  </legend>
                                        <div class="infoFirmado"></div>
                                        <?php
                                            if(!empty($data['multimediasFirmados'])){
                                                foreach ($data['multimediasFirmados'] as $keyAdj => $valueAdj) {
                                                    $returnAdjFirmado .= "<div class='items-felx-multimedias' id='ids-adjunto-multimedia-inicioexpediente-$valueAdj->id'>";
                                                    $returnAdjFirmado .= app\widgets\downloadAdjuntos\DownloadAdjuntos::widget(['modelMultimedia' => $valueAdj]);
                                                    if (!$enviado && $codigoPuma)
                                                        $returnAdjFirmado .= "<i class='fas fa-trash btn-delete-multimedia-inicioexpediente' data-id-movimiento-multimedia-inicioexpediente='ids-adjunto-multimedia-inicioexpediente-$valueAdj->id' data-url='" . \yii\helpers\Url::to(['/inicio-tramite-puma/eliminar-multimedia', 'id' => $valueAdj->id]) . "'></i>";
                                                    $returnAdjFirmado .= "</div>";
                                                    echo $returnAdjFirmado;
                                                }
                                            }

//                                            if(!empty($data['multimediasAFirmar'])){
//                                                foreach ($data['multimediasAFirmar'] as $keyAdj => $valueAdj) {
//                                                    echo $form->field($ingresoSimpleForm, 'id_archivo_firmado_del_movimiento')->hiddenInput(['value' => $valueAdj->id])->label(false);
//
//                                                    $returnAdjFirmado .= "<div class='items-felx-multimedias' id='ids-adjunto-multimedia-inicioexpediente-$valueAdj->id'>";
//                                                    $returnAdjFirmado .= app\widgets\downloadAdjuntos\DownloadAdjuntos::widget(['modelMultimedia' => $valueAdj]);
//                                                    $returnAdjFirmado .= "<i class='fas fa-trash btn-delete-multimedia-inicioexpediente' data-id-movimiento-multimedia-inicioexpediente='ids-adjunto-multimedia-inicioexpediente-$valueAdj->id' data-url='" . \yii\helpers\Url::to(['/inicio-tramite-puma/eliminar-multimedia', 'id' => $valueAdj->id]) . "'></i>";
//                                                    $returnAdjFirmado .= "</div>";
//                                                    echo $returnAdjFirmado;
//                                                }
//                                            }

                                            // Control display of widget elements
                                            echo \kartik\file\FileInput::widget([
                                                'model' => $ingresoSimpleForm,
                                                //'name' => 'archivoFirmadoDigitalmente',
                                                'name' => 'signed_file',
                                                'disabled' => $enviado || !$codigoPuma,
                                                'pluginOptions' => [
                                                    'showPreview' => false,
                                                    'showCaption' => true,
                                                    'showRemove' => true,
                                                    'showUpload' => false
                                                ],
                                            ]);

                                            echo $form->field($ingresoSimpleForm, 'signed_file')->hiddenInput()->label(false);
                                        ?>

                                        <div class="col-md-12">
                                            <?= $form->field($ingresoSimpleForm, 'id_persona_puma')->widget(Select2::classname(), [
                                                'data' => $data['firmantes'],
                                                'options' => ['placeholder' => 'Firmante', 'class'=>'select2', 'onchange' => 'buscarTipoMovimientos();'],
                                                'disabled' => $enviado || !$codigoPuma,
                                                'pluginOptions' => [
                                                    'allowClear' => true,
                                                    'multiple' => true,
                                                ],
                                            ]); ?>
                                        </div>
                                </fieldset>
                                <fieldset class="fieldset-inicio-expediente ">
                                    <legend class="legend-inicio-expediente"> Adjuntos: </legend>
                                    <div class="row">
                                        <div class="col-md-12">
                                            <?php
                                                if(!empty($data['multimediasAdjuntos'])){
                                                    foreach ($data['multimediasAdjuntos'] as $keyAdj => $valueAdj) {
                                                        //var_dump($keyAdj, $valueAdj);
                                                        $returnAdjMultimedias ='';
                                                        $returnAdjMultimedias .= "<span class='items-felx-multimedias p-2' id='ids-adjunto-multimedia-inicioexpediente-$valueAdj->id'>";
                                                        $returnAdjMultimedias .= app\widgets\downloadAdjuntos\DownloadAdjuntos::widget(['modelMultimedia' => $valueAdj]);
                                                        if (!$enviado && $codigoPuma)
                                                            $returnAdjMultimedias .= "<i class='fas fa-trash btn-delete-multimedia-inicioexpediente' "
                                                                                        . "data-id-movimiento-multimedia-inicioexpediente='ids-adjunto-multimedia-inicioexpediente-$valueAdj->id' "
                                                                                        . "data-url='" . \yii\helpers\Url::to(['/inicio-tramite-puma/eliminar-multimedia', 'id' => $valueAdj->id]) . "'></i>";
                                                        $returnAdjMultimedias .= "</span>";
                                                        echo $returnAdjMultimedias;
                                                    }
                                                }
                                            ?>
                                        </div>
                                        <div class="col-md-12 mt-2">
                                            <?=     \kartik\file\FileInput::widget([
                                                    'model' => $ingresoSimpleForm,
                                                    'name' => 'archivos_adjuntos',
                                                    'options' => [ 'multiple' => true, 'disabled' => $enviado || !$codigoPuma, ] ,
                                                    'pluginOptions' => [
                                                        'showPreview' => false,
                                                        'showCaption' => true,
                                                        'showRemove' => true,
                                                        'showUpload' => false
                                                    ]
                                                ]); ?>
                                        </div>
                                    </div>
                                </fieldset>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-6">
                        <div class="row">
                            <div class="col-md-12">
                                <fieldset class="fieldset-inicio-expediente ">
                                    <legend class="legend-inicio-expediente"> Archivo Firmado Digitalmente:  </legend>

                                    <?= $form->field($ingresoSimpleForm, 'id_organismo')->widget(Select2::classname(), [
                                        'data' => $data['organismos'],
                                        'options' => ['placeholder' => 'Organismo', 'class'=>'select2', 'onchange' => 'buscarTipoMovimientos();'],
                                        'pluginOptions' => [
                                            'allowClear' => true,
                                            'disabled' => $enviado || !$codigoPuma,
                                        ],
                                    ]); ?>

                                    <?= $form->field($ingresoSimpleForm, 'id_tipo_escrito')->widget(Select2::classname(), [
                                        'data' => $data['escritos'],
                                        'options' => ['placeholder' => 'Tipo de escrito', 'class'=>'select2'],
                                        'pluginOptions' => [
                                            'allowClear' => true,
                                            'disabled' => $enviado || !$codigoPuma,
                                        ],
                                    ]); ?>

                                    <?= $form->field($ingresoSimpleForm, 'descripcion')->textInput(['disabled' => $enviado || !$codigoPuma]) ?>

                                    <?= $form->field($ingresoSimpleForm, 'pronto_despacho')->checkbox(['disabled' => $enviado || !$codigoPuma]) ?>
                                </fieldset>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-12">
                        <?= $form->field($ingresoSimpleForm, 'accion')->widget(Select2::classname(), [
                            'data' => $data['accion'],
                            'options' => ['placeholder' => 'Seleccione la acción', 'class'=>'select2', 'onchange' => 'mostrarTextoBoton();', 'disabled' => $enviado],
                            'pluginOptions' => [
                                'allowClear' => true,
                                'disabled' => $enviado || !$codigoPuma,
                            ],
                        ]); ?>
                    </div>
                </div>
                <?php if($enviado): ?>
                    <p class="rojo"><i class="fas fa-exclamation-triangle"></i> Envío a Puma ya realizado</p>
                <?php endif; ?>

                <input type="hidden" value="<?= htmlspecialchars(json_encode($data['accion']), ENT_QUOTES, 'UTF-8') ?>" id="arrAccion">
                <div class="form-group">
                    <?php /*
                        <?= Html::submitButton('Enviar', ['class' => 'btn btn-success']) ?>
                     */ ?>
                    <?= \yii\bootstrap4\Html::submitButton(
                        'Grabar y continuar',
                        [
                            'id' => 'save-grabar',
                            'name' => 'btn-grabar',
                            'disabled' => $enviado || !$codigoPuma,
                            'class' => 'btn btn-warning',
                            'title' => 'Graba los cambios para seguir trabajando en el envío'
                        ]
                        );
                    ?>
                    <?php /*
                     <?= \yii\bootstrap4\Html::a(
                        'Volver al Proceso', app\models\Proceso::getUrlGestionProceso($ingresoSimpleForm->id_proceso_inicial),
                        [
                            'id' => 'btn-volver-al-proceso',
                            'name' => 'btn-volver-al-proceso',
                            'class' => 'btn btn-info',
                            'title' => 'Vuelve al Proceso'
                        ]
                        );
                    ?>
                    */ ?>
                </div>

                <?php ActiveForm::end(); ?>

            </div>
        </div>
    </div>
</div>

<?php
        if (isset($this->blocks) && !empty($this->blocks)):
            foreach ($this->blocks as $key => $bock) {
                if (strpos($key, 'bloquePreviewPDF') !== FALSE)
                    echo $bock;
            }
        endif;
?>
<?php
    $this->registerJsFile('@web/js/pdf-lib.min.js', ['position' => \yii\web\View::POS_END, 'depends' => [\yii\web\JqueryAsset::class]]);
?>
