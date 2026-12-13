package io.github.emersonlimaa.mylinux.desk

import android.app.Application
import android.graphics.BitmapFactory
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.emersonlimaa.mylinux.data.Store
import io.github.emersonlimaa.mylinux.net.Cable
import io.github.emersonlimaa.mylinux.net.Locator
import io.github.emersonlimaa.mylinux.net.Music
import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.PcState
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class Source { PC, PHONE }

fun autoSource(paired: Boolean, phonePlaying: Boolean?, pcPlaying: Boolean?, current: Source): Source = when {
    !paired -> Source.PHONE
    phonePlaying == true -> Source.PHONE
    pcPlaying == true -> Source.PC
    pcPlaying == null -> Source.PHONE
    else -> current
}

class DeskModel(application: Application) : AndroidViewModel(application) {
    private val store = Store(application)
    private val phoneMedia = PhoneMedia(application)

    private val _now = MutableStateFlow(System.currentTimeMillis())
    val now: StateFlow<Long> = _now.asStateFlow()

    private val _source = MutableStateFlow(Source.PHONE)
    val source: StateFlow<Source> = _source.asStateFlow()
    private var chosen = false

    private val _pc = MutableStateFlow<Music?>(null)
    val pc: StateFlow<Music?> = _pc.asStateFlow()

    private val _pcCover = MutableStateFlow<ImageBitmap?>(null)
    val pcCover: StateFlow<ImageBitmap?> = _pcCover.asStateFlow()

    private val _pcOnline = MutableStateFlow(false)
    val pcOnline: StateFlow<Boolean> = _pcOnline.asStateFlow()

    private val _paired = MutableStateFlow(store.load() != null)
    val paired: StateFlow<Boolean> = _paired.asStateFlow()

    private val _phone = MutableStateFlow<PhonePlayback?>(null)
    val phone: StateFlow<PhonePlayback?> = _phone.asStateFlow()

    private val _phoneGranted = MutableStateFlow(phoneMedia.granted())
    val phoneGranted: StateFlow<Boolean> = _phoneGranted.asStateFlow()

    private var coverKey = ""
    private var searchedAt = 0L

    init {
        repeatEvery(CLOCK_MS) { _now.value = System.currentTimeMillis() }
        repeatEvery(PHONE_MS) { readPhone() }
        repeatEvery(PC_MS) { readPc() }
    }

    private fun repeatEvery(intervalMs: Long, block: suspend () -> Unit) {
        viewModelScope.launch {
            while (isActive) {
                block()
                delay(intervalMs)
            }
        }
    }

    private fun client(): MyLinuxClient? =
        store.load()?.let { MyLinuxClient(Cable.host(it.host), it.port, it.fingerprint).withToken(it.token, it.fingerprint) }

    private fun readPhone() {
        _phoneGranted.value = phoneMedia.granted()
        _phone.value = runCatching { phoneMedia.now() }.getOrNull()
        chooseAutomatically()
    }

    private suspend fun readPc() {
        val saved = store.load()
        _paired.value = saved != null
        if (saved == null) {
            _pcOnline.value = false
            _pc.value = null
            chooseAutomatically()
            return
        }
        Cable.check(saved.port)
        val client = client() ?: return
        val state = runCatching { withContext(Dispatchers.IO) { client.state() } }.getOrNull()
        if (state == null) searchIfDue()
        _pcOnline.value = state != null
        _pc.value = state?.music
        updateCover(client, state)
        chooseAutomatically()
    }

    private suspend fun searchIfDue() {
        if (Cable.active || System.currentTimeMillis() - searchedAt < SEARCH_GAP_MS) return
        searchedAt = System.currentTimeMillis()
        Locator.rediscover(getApplication(), store)
    }

    private suspend fun updateCover(client: MyLinuxClient, state: PcState?) {
        val music = state?.music
        val key = music?.let { "${it.title}|${it.artist}|${it.cover}" }.orEmpty()
        if (key == coverKey) return
        coverKey = key
        _pcCover.value = if (music == null || music.cover.isBlank()) null else runCatching {
            val bytes = withContext(Dispatchers.IO) { client.cover() }
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
        }.getOrNull()
    }

    private fun chooseAutomatically() {
        if (chosen && _paired.value) return
        _source.value = autoSource(_paired.value, _phone.value?.playing, _pc.value?.playing, _source.value)
    }

    fun choose(source: Source) {
        chosen = true
        _source.value = source
    }

    private fun onPc(action: String) {
        viewModelScope.launch {
            runCatching { withContext(Dispatchers.IO) { client()?.music(action) } }
            delay(PC_SETTLE_MS)
            readPc()
        }
    }

    private fun onPhone(action: PhoneMedia.() -> Unit) {
        phoneMedia.action()
        readPhone()
    }

    fun playPause() = if (_source.value == Source.PC) onPc("play") else onPhone(PhoneMedia::playPause)

    fun next() = if (_source.value == Source.PC) onPc("next") else onPhone(PhoneMedia::next)

    fun previous() = if (_source.value == Source.PC) onPc("previous") else onPhone(PhoneMedia::previous)

    private companion object {
        const val CLOCK_MS = 1_000L
        const val PHONE_MS = 1_000L
        const val PC_MS = 2_000L
        const val PC_SETTLE_MS = 300L
        const val SEARCH_GAP_MS = 15_000L
    }
}
