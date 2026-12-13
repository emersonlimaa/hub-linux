package io.github.emersonlimaa.mylinux.net

import java.security.MessageDigest
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

object Pairing {
    private const val HMAC = "HmacSHA256"
    private val FIRST_BLOCK = byteArrayOf(0, 0, 0, 1)

    fun proof(code: String, fingerprintHex: String, requestId: String, iterations: Int): String =
        pbkdf2(code.toByteArray(), fingerprintHex.hexToBytes() + requestId.toByteArray(), iterations).toHex()

    fun shortFingerprint(fingerprintHex: String): String =
        fingerprintHex.take(16).uppercase().chunked(4).joinToString(" ")

    private fun pbkdf2(password: ByteArray, salt: ByteArray, iterations: Int): ByteArray {
        val mac = Mac.getInstance(HMAC).apply { init(SecretKeySpec(password, HMAC)) }
        var block = mac.doFinal(salt + FIRST_BLOCK)
        val result = block.copyOf()
        repeat(iterations - 1) {
            block = mac.doFinal(block)
            for (i in result.indices) result[i] = (result[i].toInt() xor block[i].toInt()).toByte()
        }
        return result
    }
}

fun ByteArray.toHex(): String = joinToString("") { "%02x".format(it) }

fun String.hexToBytes(): ByteArray = chunked(2).map { it.toInt(16).toByte() }.toByteArray()

fun sha256Hex(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes).toHex()
