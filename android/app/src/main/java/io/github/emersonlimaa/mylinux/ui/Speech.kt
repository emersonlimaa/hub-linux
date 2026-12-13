package io.github.emersonlimaa.mylinux.ui

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

private const val ERROR_LANGUAGE_NOT_SUPPORTED = 12
private const val ERROR_LANGUAGE_UNAVAILABLE = 13
private val ERRORS_THAT_END_SPEECH = setOf(SpeechRecognizer.ERROR_CLIENT, SpeechRecognizer.ERROR_SPEECH_TIMEOUT)

class Speech(private val context: Context) {
    var listening by mutableStateOf(false)
        private set
    var partial by mutableStateOf("")
        private set
    private var recognizer: SpeechRecognizer? = null

    fun available(): Boolean = SpeechRecognizer.isRecognitionAvailable(context)

    fun start(onFinal: (String) -> Unit, onError: (String) -> Unit) {
        destroy()
        val created = SpeechRecognizer.createSpeechRecognizer(context)
        recognizer = created
        created.setRecognitionListener(listener(onFinal, onError))
        partial = ""
        listening = true
        created.startListening(recognizeIntent())
    }

    fun stop() {
        recognizer?.stopListening()
    }

    fun destroy() {
        recognizer?.destroy()
        recognizer = null
        listening = false
    }

    private fun listener(onFinal: (String) -> Unit, onError: (String) -> Unit) = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {}
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {}
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onEvent(eventType: Int, params: Bundle?) {}

        override fun onPartialResults(partialResults: Bundle?) {
            best(partialResults).takeIf { it.isNotBlank() }?.let { partial = it }
        }

        override fun onResults(results: Bundle?) {
            val text = best(results).ifBlank { partial }
            finish()
            if (text.isBlank()) onError(speechError(SpeechRecognizer.ERROR_NO_MATCH)) else onFinal(text)
        }

        override fun onError(error: Int) {
            val said = partial
            finish()
            when {
                said.isNotBlank() && error in ERRORS_THAT_END_SPEECH -> onFinal(said)
                error == SpeechRecognizer.ERROR_CLIENT -> {}
                else -> onError(speechError(error))
            }
        }
    }

    private fun recognizeIntent() = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR")
        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.packageName)
    }

    private fun finish() {
        destroy()
        partial = ""
    }

    private fun best(bundle: Bundle?): String =
        bundle?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim().orEmpty()
}

internal fun speechError(code: Int): String = when (code) {
    SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "Não ouvi nada. Toque no microfone e fale o pedido."
    SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> MIC_PERMISSION_MESSAGE
    SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT, SpeechRecognizer.ERROR_SERVER ->
        "O reconhecimento de voz do celular precisa de internet (ou do português baixado para usar sem internet)."
    SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "O microfone está ocupado. Tente de novo."
    SpeechRecognizer.ERROR_AUDIO -> "O microfone do celular não funcionou."
    ERROR_LANGUAGE_NOT_SUPPORTED, ERROR_LANGUAGE_UNAVAILABLE ->
        "O reconhecimento de voz do celular não tem português. Baixe o idioma nas configurações de voz do Google."
    else -> "A voz não funcionou (erro $code). Tente de novo."
}

internal const val MIC_PERMISSION_MESSAGE =
    "Sem o microfone não dá para falar. Libere em Configurações → Apps → MyLinux → Permissões."
internal const val NO_SPEECH_MESSAGE =
    "Este celular não tem reconhecimento de voz. Instale ou ative o app do Google para falar os pedidos."
