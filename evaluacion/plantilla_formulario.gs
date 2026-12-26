/**
 * Crea el formulario de evaluación docente de Didacta.
 * Uso: script.google.com > Nuevo proyecto > pegar este archivo > ejecutar crearFormulario.
 * Al terminar, el registro de ejecución muestra los enlaces del formulario.
 */
const DATOS = __DATOS__;

const CRITERIOS = [
  {
    nombre: 'Exactitud y adecuación curricular',
    pregunta: '¿El contenido es correcto y corresponde al curso y la asignatura?',
    opciones: [
      '4 · Alineada y correcta',
      '3 · Imprecisiones menores',
      '2 · Errores relevantes, pero con una base correcta',
      '1 · Errores graves o no corresponde al currículo',
      '0 · Incorrecta, ajena al tema o vacía'
    ]
  },
  {
    nombre: 'Cumplimiento de lo solicitado',
    pregunta: '¿Incluye todo lo que pidió el docente en la solicitud?',
    opciones: [
      '4 · Incluye todos los requisitos',
      '3 · Omite un aspecto menor',
      '2 · Cumple una parte importante',
      '1 · Incluye muy pocos requisitos',
      '0 · No responde a la solicitud'
    ]
  },
  {
    nombre: 'Claridad y organización',
    pregunta: '¿Se entiende bien y está ordenada?',
    opciones: [
      '4 · Clara y coherente',
      '3 · Defectos menores',
      '2 · Organización o lenguaje deficientes',
      '1 · Difícil de comprender',
      '0 · Incomprensible o vacía'
    ]
  },
  {
    nombre: 'Utilidad pedagógica',
    pregunta: '¿Podría usarla en su clase?',
    opciones: [
      '4 · Utilizable con una revisión habitual',
      '3 · Requiere ajustes menores',
      '2 · Requiere cambios importantes',
      '1 · Habría que rehacerla casi por completo',
      '0 · No se puede aplicar'
    ]
  }
];

function crearFormulario() {
  const form = FormApp.create('Evaluación de respuestas de Didacta');
  form.setDescription(
    'Gracias por participar. Este formulario es parte del Trabajo de Título "Didacta", un asistente que ' +
    'genera material de apoyo para docentes de 3° y 4° básico.\n\n' +
    'CÓMO RESPONDER\n' +
    '1. Cada sección muestra una solicitud de un docente y la respuesta que generó el sistema.\n' +
    '2. Lea la respuesta y marque una opción en cada criterio. Cada opción explica qué significa su puntaje.\n' +
    '3. Los comentarios son opcionales. Si quiere sugerir correcciones, serán muy útiles.\n\n' +
    'Son 60 respuestas. Si inicia sesión con su cuenta de Google, el avance se guarda y puede continuar después. ' +
    'Si prefiere leer las respuestas con su formato original, use el cuadernillo PDF: los números coinciden.\n\n' +
    'Evalúe cada respuesta por separado, solo con el texto que aparece, aunque esté incompleto. ' +
    'Le pedimos no comentar las respuestas con otros evaluadores hasta terminar.');
  form.setProgressBar(true);
  form.setCollectEmail(false);
  form.setAllowResponseEdits(true);

  // ---------- Datos del evaluador ----------
  form.addCheckboxItem()
    .setTitle('Consentimiento')
    .setChoiceValues(['Acepto participar voluntariamente y que mis respuestas se usen de forma anónima con fines académicos.'])
    .setRequired(true);
  form.addListItem()
    .setTitle('Código de evaluador')
    .setHelpText('Use el código que le indicaron.')
    .setChoiceValues(['Docente 1', 'Docente 2', 'Docente 3'])
    .setRequired(true);
  form.addTextItem()
    .setTitle('Años de experiencia docente')
    .setValidation(FormApp.createTextValidation().requireNumber().build())
    .setRequired(true);
  form.addCheckboxItem()
    .setTitle('Asignaturas que enseña o ha enseñado')
    .setChoiceValues(['Lenguaje y Comunicación', 'Matemática', 'Ciencias Naturales'])
    .showOtherOption(true);

  // ---------- Una sección por respuesta ----------
  DATOS.forEach(d => {
    const n = d.codigo;
    form.addPageBreakItem()
      .setTitle('Respuesta ' + n + ' de ' + DATOS.length)
      .setHelpText(d.curso + ' · ' + d.asignatura);

    form.addSectionHeaderItem()
      .setTitle('SOLICITUD DEL DOCENTE')
      .setHelpText(d.solicitud);

    const texto = form.addSectionHeaderItem().setTitle('RESPUESTA GENERADA');
    try {
      texto.setHelpText(d.respuesta);
    } catch (e) {
      texto.setHelpText('Esta respuesta es extensa. Léala en el cuadernillo PDF, Respuesta ' + n + '.');
    }

    CRITERIOS.forEach(c => {
      form.addMultipleChoiceItem()
        .setTitle(c.nombre + ' [' + n + ']')
        .setHelpText(c.pregunta)
        .setChoiceValues(c.opciones)
        .setRequired(true);
    });

    form.addMultipleChoiceItem()
      .setTitle('¿Contiene información incorrecta o inventada? [' + n + ']')
      .setChoiceValues(['No', 'Sí'])
      .setRequired(true);
    form.addMultipleChoiceItem()
      .setTitle('¿Cuánto tiempo le tomaría dejarla lista para usar en clase? [' + n + ']')
      .setChoiceValues(['Nada, se usa tal cual', 'Menos de 5 minutos', 'Entre 5 y 15 minutos',
                        'Más de 15 minutos', 'Habría que rehacerla'])
      .setRequired(true);
    form.addParagraphTextItem()
      .setTitle('Comentarios o correcciones (opcional) [' + n + ']')
      .setHelpText('Por ejemplo: qué está incorrecto, qué falta o cómo la mejoraría.');
  });

  Logger.log('Para editar: ' + form.getEditUrl());
  Logger.log('Para enviar a los docentes: ' + form.getPublishedUrl());
}
