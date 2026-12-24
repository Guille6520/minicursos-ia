<?php
// Crea desde cero el curso de prueba: un alumno, la actividad SCORM con los ajustes que Moodle
// trae por defecto y las preguntas importadas. Si el curso ya existía, lo borra con sus notas.

define('CLI_SCRIPT', true);
require('/var/www/html/config.php');
require_once($CFG->libdir . '/clilib.php');
require_once($CFG->libdir . '/testing/generator/lib.php');
require_once($CFG->dirroot . '/course/lib.php');
require_once($CFG->dirroot . '/user/lib.php');
require_once($CFG->dirroot . '/question/editlib.php');
require_once($CFG->dirroot . '/question/format/xml/format.php');
require_once($CFG->dirroot . '/mod/scorm/locallib.php');

\core\session\manager::set_user(get_admin());
$generador = new testing_data_generator();

if ($viejo = $DB->get_record('course', ['shortname' => 'minicurso'])) {
    delete_course($viejo, false);
}
$curso = $generador->create_course(['shortname' => 'minicurso', 'fullname' => 'Prueba del minicurso']);

$alumno = $DB->get_record('user', ['username' => 'alumno', 'deleted' => 0]);
if (!$alumno) {
    $alumno = $generador->create_user([
        'username' => 'alumno', 'firstname' => 'Alumno', 'lastname' => 'De Prueba',
        'email' => 'alumno@example.com',
    ]);
}
update_internal_user_password($alumno, getenv('CLAVE_ALUMNO'));
$generador->enrol_user($alumno->id, $curso->id, 'student');

// El generador de Moodle trae un ajuste distinto al del formulario: pongo el del formulario
$ajustes = get_config('scorm');
$borrador = file_get_unused_draft_itemid();
get_file_storage()->create_file_from_pathname([
    'component' => 'user', 'filearea' => 'draft', 'itemid' => $borrador, 'filepath' => '/',
    'contextid' => context_user::instance($USER->id)->id, 'filename' => 'curso_scorm12.zip',
], '/tmp/prueba/curso.zip');
$scorm = $generador->create_module('scorm', [
    'course' => $curso->id, 'name' => 'Minicurso', 'packagefile' => $borrador,
    'grademethod' => $ajustes->grademethod,
]);
$lecciones = $DB->get_records('scorm_scoes', ['scorm' => $scorm->id, 'scormtype' => 'sco'], 'sortorder');
cli_writeln('SCORM importado: ' . count($lecciones) . ' lecciones');
foreach ($lecciones as $x) {
    cli_writeln("  {$x->title}");
}

$banco = \core_question\local\bank\question_bank_helper::get_default_open_instance_system_type($curso, true);
$contexto = context_module::instance($banco->id);
$categoria = question_get_default_category($contexto->id, true);
$formato = new qformat_xml();
$formato->setCategory($categoria);
$formato->setContexts([$contexto]);
$formato->setCourse($curso);
$formato->setFilename('/tmp/prueba/preguntas.xml');
$formato->setRealfilename('preguntas_moodle.xml');
$formato->setMatchgrades('error');
$formato->setCatfromfile(true);
$formato->setContextfromfile(true);
$formato->setStoponerror(true);
ob_start();
$bien = $formato->importpreprocess() && $formato->importprocess() && $formato->importpostprocess();
$salida = trim(html_to_text(ob_get_clean(), 0, false));
if (!$bien) {
    cli_error("La importación de preguntas ha fallado:\n{$salida}");
}
cli_writeln('Preguntas importadas. Para verlas: php /tmp/prueba/resultado.php');
cli_writeln("Actividad: {$CFG->wwwroot}/mod/scorm/view.php?id={$scorm->cmid}");
