// Every text of the screen, in both languages.
// `speechLang` is the code the browser needs for listening and speaking.

export const TEXT = {
  es: {
    speechLang: "es-MX",
    appTagline: "Tus ojos en la cocina",
    start: "Toca para empezar",
    startHint: "Necesito permiso para usar la cámara y el micrófono.",
    welcome:
      "Bienvenido a VeoPorTi. Sostén un objeto frente a la cámara y di: " +
      "qué es esto, lee la fecha, o revisa la fruta. " +
      "También puedes tocar la pantalla para hablar.",
    help:
      "Puedes decir: qué es esto, para identificar un objeto. " +
      "Lee la fecha, para saber cuándo caduca un producto. " +
      "Revisa la fruta, para saber si está en buen estado. " +
      "Repite, para escuchar otra vez la respuesta. " +
      "Inglés, para cambiar de idioma.",
    commands: {
      identify: { label: "¿Qué es esto?", hint: "Identifica el objeto" },
      read_date: { label: "Lee la fecha", hint: "Fecha de caducidad" },
      check_fruit: { label: "Revisa la fruta", hint: "¿Está en buen estado?" },
    },
    status: {
      idle: "Listo",
      listening: "Escuchando…",
      capturing: "Tomando la foto…",
      thinking: "Analizando…",
      speaking: "Respondiendo…",
    },
    talk: "Toca para hablar",
    talkOff: "Tu navegador no reconoce la voz. Usa los botones.",
    handsFree: "Manos libres",
    repeat: "Repetir",
    helpButton: "Ayuda",
    install: "Instalar",
    switchLanguage: "English",
    switchedLanguage: "Idioma: español.",
    notUnderstood: "No entendí. Di ayuda para escuchar las opciones.",
    nothingToRepeat: "Todavía no hay una respuesta que repetir.",
    errorNetwork: "No pude conectarme al servidor. Revisa tu conexión e inténtalo de nuevo.",
    errorCamera: "No puedo usar la cámara. Elige una foto con el botón.",
    errorMic: "No puedo usar el micrófono. Usa los botones.",
    errorServer: "El servidor tuvo un problema. Inténtalo de nuevo.",
    choosePhoto: "Elegir una foto",
    backToCamera: "Volver a la cámara",
    cameraOff: "Cámara no disponible. Elige una foto.",
    photoAlt: "Foto analizada",
    pickedAlt: "Foto elegida",
    answerTitle: "Respuesta",
    answerEmpty: "Aquí aparecerá la respuesta.",
    heard: "Escuché",
    why: "¿Por qué? (lógica difusa)",
    score: "Estado",
    daysLeft: (days) =>
      days < 0 ? `caducó hace ${-days} días` : days === 0 ? "caduca hoy" : `faltan ${days} días`,
    unsure: "sin confirmar",
    source: {
      text: "Leída del texto de la etiqueta (Rekognition)",
      vision: "Leída por el modelo de visión (Bedrock)",
    },
    condition: { good: "Bueno", fair: "Regular", doubtful: "Dudoso", bad: "Malo" },
    inputs: { ripeness: "Madurez", damage: "Daño", dark_area: "Área oscura",
              rot_signs: "Señales de podrido (red propia)" },
    notMeasured: "no medida",
    mold: "Moho detectado",
    observedTitle: "Lo que se observó",
    observed: {
      skin: "Piel",
      spots: "Manchas",
      dark_patches: "Zonas oscuras",
      soft_or_sunken: "Blando o hundido",
    },
    values: {
      smooth: "lisa", "slightly wrinkled": "algo arrugada", "very wrinkled": "muy arrugada",
      none: "ninguna", few: "pocas", many: "muchas", small: "pequeñas", large: "grandes",
      true: "sí", false: "no",
    },
    rulesTitle: "Reglas que se activaron",
    shortcuts: "Teclado: 1, 2, 3 = comandos · Espacio = hablar · R = repetir · L = idioma",
  },

  en: {
    speechLang: "en-US",
    appTagline: "Your eyes in the kitchen",
    start: "Tap to start",
    startHint: "I need permission to use the camera and the microphone.",
    welcome:
      "Welcome to VeoPorTi. Hold an object in front of the camera and say: " +
      "what is this, read the date, or check the fruit. " +
      "You can also tap the screen to speak.",
    help:
      "You can say: what is this, to identify an object. " +
      "Read the date, to know when a product expires. " +
      "Check the fruit, to know if it is in good condition. " +
      "Repeat, to hear the answer again. " +
      "Spanish, to change the language.",
    commands: {
      identify: { label: "What is this?", hint: "Identify the object" },
      read_date: { label: "Read the date", hint: "Expiration date" },
      check_fruit: { label: "Check the fruit", hint: "Is it in good condition?" },
    },
    status: {
      idle: "Ready",
      listening: "Listening…",
      capturing: "Taking the photo…",
      thinking: "Analyzing…",
      speaking: "Answering…",
    },
    talk: "Tap to speak",
    talkOff: "Your browser cannot recognize speech. Use the buttons.",
    handsFree: "Hands-free",
    repeat: "Repeat",
    helpButton: "Help",
    install: "Install",
    switchLanguage: "Español",
    switchedLanguage: "Language: English.",
    notUnderstood: "I did not understand. Say help to hear the options.",
    nothingToRepeat: "There is no answer to repeat yet.",
    errorNetwork: "I could not reach the server. Check your connection and try again.",
    errorCamera: "I cannot use the camera. Choose a photo with the button.",
    errorMic: "I cannot use the microphone. Use the buttons.",
    errorServer: "The server had a problem. Please try again.",
    choosePhoto: "Choose a photo",
    backToCamera: "Back to the camera",
    cameraOff: "Camera not available. Choose a photo.",
    photoAlt: "Analyzed photo",
    pickedAlt: "Chosen photo",
    answerTitle: "Answer",
    answerEmpty: "The answer will appear here.",
    heard: "I heard",
    why: "Why? (fuzzy logic)",
    score: "Condition",
    daysLeft: (days) =>
      days < 0 ? `expired ${-days} days ago` : days === 0 ? "expires today" : `${days} days left`,
    unsure: "not confirmed",
    source: {
      text: "Read from the label text (Rekognition)",
      vision: "Read by the vision model (Bedrock)",
    },
    condition: { good: "Good", fair: "Fair", doubtful: "Doubtful", bad: "Bad" },
    inputs: { ripeness: "Ripeness", damage: "Damage", dark_area: "Dark area",
              rot_signs: "Rot signs (our own network)" },
    notMeasured: "not measured",
    mold: "Mold detected",
    observedTitle: "What was observed",
    observed: {
      skin: "Skin",
      spots: "Spots",
      dark_patches: "Dark patches",
      soft_or_sunken: "Soft or sunken",
    },
    values: {
      smooth: "smooth", "slightly wrinkled": "slightly wrinkled", "very wrinkled": "very wrinkled",
      none: "none", few: "few", many: "many", small: "small", large: "large",
      true: "yes", false: "no",
    },
    rulesTitle: "Rules that fired",
    shortcuts: "Keyboard: 1, 2, 3 = commands · Space = speak · R = repeat · L = language",
  },
};
