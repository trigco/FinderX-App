package com.finderx.app.net

import java.io.ByteArrayInputStream
import java.net.InetSocketAddress
import java.security.MessageDigest
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.security.interfaces.ECPublicKey
import java.security.interfaces.RSAPublicKey
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import javax.net.ssl.SNIHostName
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket

/** Fetches the full TLS certificate chain for a host the way the big
 * checker apps show it — every certificate in the chain with its subject,
 * issuer, validity, fingerprint and key details. Pure Android/Java TLS,
 * so the chain is exactly what this phone was presented with. */
object TlsChain {

    fun fetch(host: String, port: Int = 443): String {
        val clean = host.trim().substringAfter("://").substringBefore("/").substringBefore(":")
        if (clean.isBlank()) return "No host"
        var socket: SSLSocket? = null
        return try {
            val context = SSLContext.getDefault()
            val raw = context.socketFactory.createSocket() as SSLSocket
            socket = raw
            raw.connect(InetSocketAddress(clean, port), 9000)
            raw.soTimeout = 9000
            try {
                val params = raw.sslParameters
                params.serverNames = listOf(SNIHostName(clean))
                raw.sslParameters = params
            } catch (e: Exception) {
                // SNI is a nicety; the handshake matters more.
            }
            raw.startHandshake()
            val session = raw.session
            val certs = session.peerCertificates
                .mapNotNull { cert ->
                    try {
                        CertificateFactory.getInstance("X.509")
                            .generateCertificate(ByteArrayInputStream(cert.encoded)) as X509Certificate
                    } catch (e: Exception) {
                        null
                    }
                }
            if (certs.isEmpty()) return "No certificates presented"
            val out = StringBuilder()
            out.append("Protocol: ").append(session.protocol).append('\n')
            out.append("Cipher: ").append(session.cipherSuite).append('\n')
            certs.forEachIndexed { index, cert ->
                out.append("\n—— Certificate ${index + 1} ——\n")
                out.append(describe(cert))
            }
            out.toString().trim()
        } catch (e: Exception) {
            "Certificate chain could not be loaded: ${e.message ?: e.javaClass.simpleName}"
        } finally {
            try {
                socket?.close()
            } catch (e: Exception) {
                // already closed
            }
        }
    }

    private fun colonHex(bytes: ByteArray): String =
        bytes.joinToString(":") { "%02x".format(it) }

    private fun describe(cert: X509Certificate): String {
        val fmt = SimpleDateFormat("yyyy-MM-dd HH:mm:ss z", Locale.US)
        val now = Date()
        val daysLeft = ((cert.notAfter.time - now.time) / 86_400_000L)
        val keyInfo = when (val key = cert.publicKey) {
            is RSAPublicKey -> "RSA · ${key.modulus.bitLength()} bits"
            is ECPublicKey -> "EC · ${key.params.order.bitLength()} bits"
            else -> cert.publicKey.algorithm
        }
        val keyUsageNames = listOf(
            "Digital signature", "Non-repudiation", "Key encipherment",
            "Data encipherment", "Key agreement", "Certificate signing",
            "CRL signing", "Encipher only", "Decipher only",
        )
        val usages = cert.keyUsage?.let { ku ->
            keyUsageNames.indices
                .filter { i -> i < ku.size && ku[i] }
                .joinToString(", ") { keyUsageNames[it] }
        }.orEmpty()
        val sans = try {
            cert.subjectAlternativeNames
                ?.mapNotNull { pair -> pair.getOrNull(1)?.toString() }
                ?.joinToString(", ")
                .orEmpty()
        } catch (e: Exception) {
            ""
        }
        val fingerprint = colonHex(MessageDigest.getInstance("SHA-256").digest(cert.encoded))
        val serial = cert.serialNumber.toString(16).let { hex ->
            hex.padStart((hex.length + 1) / 2 * 2, '0')
                .chunked(2).joinToString(":")
        }
        return buildString {
            append("Subject: ").append(cert.subjectX500Principal.name).append('\n')
            append("Issuer: ").append(cert.issuerX500Principal.name).append('\n')
            append("Version: ").append(cert.version).append('\n')
            append("Serial: ").append(serial).append('\n')
            append("Valid from: ").append(fmt.format(cert.notBefore)).append('\n')
            append("Valid until: ").append(fmt.format(cert.notAfter)).append('\n')
            append("Validity: ").append(
                when {
                    now.before(cert.notBefore) -> "Not yet valid"
                    now.after(cert.notAfter) -> "EXPIRED"
                    else -> "Valid · $daysLeft days left"
                },
            ).append('\n')
            append("Signature algorithm: ").append(cert.sigAlgName).append('\n')
            append("Public key: ").append(keyInfo).append('\n')
            if (usages.isNotBlank()) append("Key usage: ").append(usages).append('\n')
            append("Basic constraints: ").append(
                if (cert.basicConstraints >= 0) "CA:TRUE" else "CA:FALSE",
            ).append('\n')
            if (sans.isNotBlank()) append("Alt names: ").append(sans).append('\n')
            append("SHA-256: ").append(fingerprint)
        }
    }
}
