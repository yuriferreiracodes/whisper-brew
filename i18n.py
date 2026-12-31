"""Interface text in English, Brazilian Portuguese and Spanish."""

import ctypes

LANGUAGES = {"en": "English", "pt": "Português (Brasil)", "es": "Español"}

TEXT = {
    # Status
    "setup": ("Finish the setup to start", "Termine a configuração para começar",
              "Termina la configuración para empezar"),
    "loading": ("Loading model…", "Carregando o modelo…", "Cargando el modelo…"),
    "idle": ("Ready — hold {key} or click the button", "Pronto — segure {key} ou clique no botão",
             "Listo — mantén pulsada {key} o haz clic en el botón"),
    "recording": ("Recording… (release the key or click to stop)",
                  "Gravando… (solte a tecla ou clique para parar)",
                  "Grabando… (suelta la tecla o haz clic para parar)"),
    "transcribing": ("Transcribing…", "Transcrevendo…", "Transcribiendo…"),
    "mic_error": ("Microphone error — try again", "Erro no microfone — tente de novo",
                  "Error del micrófono — inténtalo de nuevo"),
    "failed": ("Transcription failed. Right-click the microphone to try the same recording again.",
               "A transcrição falhou. Clique com o botão direito no microfone para tentar a mesma gravação de novo.",
               "La transcripción falló. Haz clic derecho en el micrófono para reintentar la misma grabación."),
    "copied": ("Could not type in the window. The text is copied: press Ctrl+V where you want it.",
               "Não foi possível digitar na janela. O texto está copiado: aperte Ctrl+V onde quiser.",
               "No se pudo escribir en la ventana. El texto está copiado: pulsa Ctrl+V donde quieras."),
    "error": ("Error — see whisper_brew.log", "Erro — veja whisper_brew.log",
              "Error — consulta whisper_brew.log"),
    "running": ("Whisper Brew is already running. Check the system tray.",
                "O Whisper Brew já está aberto. Veja na bandeja do sistema.",
                "Whisper Brew ya está abierto. Búscalo en la bandeja del sistema."),
    # Menu
    "record": ("Record / stop", "Gravar / parar", "Grabar / parar"),
    "retry_last": ("Transcribe the last recording again", "Transcrever a última gravação de novo",
                   "Transcribir de nuevo la última grabación"),
    "repair": ("Repair the voice model…", "Reparar o modelo de voz…", "Reparar el modelo de voz…"),
    "show_button": ("Show floating button", "Mostrar botão flutuante", "Mostrar botón flotante"),
    "settings": ("Settings…", "Configurações…", "Configuración…"),
    "open_log": ("Open log", "Abrir log", "Abrir registro"),
    "quit": ("Quit", "Sair", "Salir"),
    "tooltip": ("Whisper Brew — click or hold {key}", "Whisper Brew — clique ou segure {key}",
                "Whisper Brew — haz clic o mantén pulsada {key}"),
    # Settings
    "settings_title": ("Settings", "Configurações", "Configuración"),
    "ui_language": ("App language", "Idioma do app", "Idioma de la aplicación"),
    "automatic": ("Automatic", "Automático", "Automático"),
    "microphone": ("Microphone", "Microfone", "Micrófono"),
    "default_mic": ("Windows default", "Padrão do Windows", "Predeterminado de Windows"),
    "hotkey": ("Hold to speak", "Segure para falar", "Mantén pulsada para hablar"),
    "language": ("I speak in", "Eu falo em", "Hablo en"),
    "terms": ("Names and technical terms you often say", "Nomes e termos técnicos que você usa muito",
              "Nombres y términos técnicos que usas mucho"),
    "autostart": ("Start with Windows", "Iniciar com o Windows", "Iniciar con Windows"),
    "log_transcripts": ("Save what I dictate in the log file", "Salvar o que eu dito no arquivo de log",
                        "Guardar lo que dicto en el archivo de registro"),
    "save": ("Save", "Salvar", "Guardar"),
    "cancel": ("Cancel", "Cancelar", "Cancelar"),
    "save_failed": ("Could not save the settings. See whisper_brew.log.",
                    "Não foi possível salvar as configurações. Veja whisper_brew.log.",
                    "No se pudo guardar la configuración. Consulta whisper_brew.log."),
    # First-run guide
    "welcome_title": ("Speak. It types.", "Fale. Ele digita.", "Habla. Él escribe."),
    "welcome_body": ("Hold a key, talk, and your words appear in any app.\nYour voice never leaves this PC.",
                     "Segure uma tecla, fale, e o texto aparece em qualquer app.\nSua voz não sai deste PC.",
                     "Mantén pulsada una tecla, habla y el texto aparece en cualquier app.\n"
                     "Tu voz no sale de este PC."),
    "demo": ("Hi team, the new version is ready to test", "Oi, time, a nova versão está pronta para teste",
             "Hola, equipo, la nueva versión está lista para probar"),
    "made_by": ("Made by {link}", "Feito por {link}", "Hecho por {link}"),
    "options_title": ("Make it yours", "Deixe do seu jeito", "Ajústalo a tu gusto"),
    "model_title": ("Get the voice model", "Baixe o modelo de voz", "Descarga el modelo de voz"),
    "checking": ("Checking your PC…", "Verificando seu PC…", "Comprobando tu PC…"),
    "need_gpu": ("NVIDIA GPU found. You get the fast, most accurate model.\nOne download of {size}. "
                 "After that, it works offline.",
                 "Placa NVIDIA encontrada. Você vai usar o modelo rápido e mais preciso.\n"
                 "Um único download de {size}. Depois, funciona offline.",
                 "Se encontró una GPU NVIDIA. Usarás el modelo rápido y más preciso.\n"
                 "Una sola descarga de {size}. Después funciona sin conexión."),
    "need_cpu": ("No compatible NVIDIA GPU found. You get a smaller model that runs on the CPU.\n"
                 "One download of {size}. After that, it works offline.",
                 "Nenhuma placa NVIDIA compatível encontrada. Você vai usar um modelo menor, na CPU.\n"
                 "Um único download de {size}. Depois, funciona offline.",
                 "No se encontró una GPU NVIDIA compatible. Usarás un modelo más pequeño en la CPU.\n"
                 "Una sola descarga de {size}. Después funciona sin conexión."),
    "downloading": ("Downloading… {done} of {size}", "Baixando… {done} de {size}",
                    "Descargando… {done} de {size}"),
    "model_ready": ("All set. The model is ready.", "Tudo certo. O modelo está pronto.",
                    "Todo listo. El modelo está preparado."),
    "model_failed": ("That did not work. Check your connection and free disk space, then try again.\n"
                     "Details are in whisper_brew.log.",
                     "Não funcionou. Confira a internet e o espaço em disco e tente de novo.\n"
                     "Os detalhes estão em whisper_brew.log.",
                     "No funcionó. Revisa la conexión y el espacio en disco e inténtalo de nuevo.\n"
                     "Los detalles están en whisper_brew.log."),
    "model_broken": ("The voice model did not open. The file may be damaged.\nDownload it again ({size}).",
                     "O modelo de voz não abriu. O arquivo pode estar danificado.\nBaixe de novo ({size}).",
                     "El modelo de voz no se abrió. El archivo puede estar dañado.\n"
                     "Descárgalo de nuevo ({size})."),
    "try_title": ("Try it now", "Teste agora", "Pruébalo ahora"),
    "try_body": ("Click the box, hold {key}, say something and let go.",
                 "Clique na caixa, segure {key}, fale algo e solte.",
                 "Haz clic en el cuadro, mantén pulsada {key}, di algo y suelta."),
    "try_hint": ("Your words appear here", "Suas palavras aparecem aqui", "Tus palabras aparecen aquí"),
    "back": ("Back", "Voltar", "Atrás"),
    "next": ("Next", "Avançar", "Siguiente"),
    "download": ("Download", "Baixar", "Descargar"),
    "retry": ("Try again", "Tentar de novo", "Reintentar"),
    "finish": ("Finish", "Concluir", "Finalizar"),
}

_current = "en"


def set_language(setting):
    """Use a language code, or follow Windows when the setting is "auto"."""
    global _current
    if setting == "auto":
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        setting = {0x16: "pt", 0x0A: "es"}.get(primary, "en")
    _current = setting


def current_language():
    return _current


def t(name, /, **values):
    return TEXT[name][tuple(LANGUAGES).index(_current)].format(**values)
