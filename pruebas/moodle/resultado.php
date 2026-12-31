<?php
// Lo que Moodle tiene guardado: preguntas, estado de cada lección por intento y nota final.

define('CLI_SCRIPT', true);
require('/var/www/html/config.php');
require_once($CFG->libdir . '/clilib.php');
require_once($CFG->libdir . '/gradelib.php');

$curso = $DB->get_record('course', ['shortname' => 'minicurso'], '*', MUST_EXIST);
$alumno = $DB->get_record('user', ['username' => 'alumno', 'deleted' => 0], '*', MUST_EXIST);
$scorm = $DB->get_record('scorm', ['course' => $curso->id], '*', MUST_EXIST);

$preguntas = $DB->get_records_sql("
    SELECT q.id, q.name, q.questiontext, q.generalfeedback, c.name AS categoria
      FROM {question} q
      JOIN {question_versions} v ON v.questionid = q.id
      JOIN {question_bank_entries} e ON e.id = v.questionbankentryid
      JOIN {question_categories} c ON c.id = e.questioncategoryid
      JOIN {context} x ON x.id = c.contextid AND x.contextlevel = :nivel
      JOIN {course_modules} m ON m.id = x.instanceid AND m.course = :curso
  ORDER BY q.id", ['nivel' => CONTEXT_MODULE, 'curso' => $curso->id]);
cli_heading('Preguntas: ' . count($preguntas));
$categoria = '';
foreach ($preguntas as $p) {
    if ($p->categoria !== $categoria) {
        $categoria = $p->categoria;
        cli_writeln("[{$categoria}]");
    }
    $buenas = $DB->get_records_select('question_answers', 'question = ? AND fraction > 0.99', [$p->id]);
    $opciones = $DB->count_records('question_answers', ['question' => $p->id]);
    cli_writeln('- ' . html_to_text($p->questiontext, 0, false));
    foreach ($buenas as $b) {
        cli_writeln("    correcta (de {$opciones}): " . html_to_text($b->answer, 0, false));
    }
    cli_writeln('    explicación: ' . html_to_text($p->generalfeedback, 0, false));
}

cli_heading('SCORM');
$valores = $DB->get_records_sql("
    SELECT v.id, a.attempt, s.title, s.sortorder, e.element, v.value
      FROM {scorm_attempt} a
      JOIN {scorm_scoes_value} v ON v.attemptid = a.id
      JOIN {scorm_scoes} s ON s.id = v.scoid
      JOIN {scorm_element} e ON e.id = v.elementid
     WHERE a.scormid = :scorm AND a.userid = :alumno
  ORDER BY a.attempt, s.sortorder, e.element", ['scorm' => $scorm->id, 'alumno' => $alumno->id]);
$tabla = [];
foreach ($valores as $v) {
    $tabla["Intento {$v->attempt}, {$v->title}"][$v->element] = $v->value;
}
foreach ($tabla as $nombre => $x) {
    cli_writeln("{$nombre}\n    estado " . ($x['cmi.core.lesson_status'] ?? '-')
        . ', nota ' . ($x['cmi.core.score.raw'] ?? '-')
        . ', tiempo ' . ($x['cmi.core.total_time'] ?? '-')
        . ', guardado ' . ($x['cmi.suspend_data'] ?? '-'));
}

$notas = grade_get_grades($curso->id, 'mod', 'scorm', $scorm->id, $alumno->id);
$nota = $notas->items[0]->grades[$alumno->id];
cli_writeln('Libro de calificaciones: ' . ($nota->grade === null ? 'sin nota' : $nota->str_long_grade));
