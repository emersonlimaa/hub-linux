package io.github.emersonlimaa.mylinux.net

import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.X509TrustManager

class CertificateChanged(val seen: String) :
    CertificateException("O certificado do PC mudou. Se você não reinstalou o MyLinux, não continue.")

class PinnedTrust(private val expected: String?) : X509TrustManager {
    @Volatile var seen: String? = null
        private set

    override fun checkServerTrusted(chain: Array<out X509Certificate>, authType: String) {
        val fingerprint = sha256Hex(chain.first().encoded)
        seen = fingerprint
        if (expected != null && !fingerprint.equals(expected, ignoreCase = true)) throw CertificateChanged(fingerprint)
    }

    override fun checkClientTrusted(chain: Array<out X509Certificate>, authType: String) =
        throw CertificateException("sem certificado de cliente")

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()

    fun socketFactory(): SSLSocketFactory =
        SSLContext.getInstance("TLS").apply { init(null, arrayOf(this@PinnedTrust), SecureRandom()) }.socketFactory
}
