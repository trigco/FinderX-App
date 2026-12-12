import java.io.File
import java.util.Base64

// Fonts ship as base64 text (the repo push path is text-only); decode
// them into res/font at configuration time, before resource processing.
// (Imports are required: in a .kts script `java` alone resolves to the
// java plugin extension, not the java package.)
val fxFontsDir = file("src/main/res/font")
file("fonts-b64").listFiles()?.forEach { f ->
    if (f.name.endsWith(".ttf.b64")) {
        val out = File(fxFontsDir, f.name.removeSuffix(".b64"))
        if (!out.exists()) {
            fxFontsDir.mkdirs()
            out.writeBytes(Base64.getDecoder().decode(f.readText().replace("\n", "").trim()))
        }
    }
}

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.chaquo.python")
}

android {
    namespace = "com.finderx.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.finderx.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 66
        versionName = "1.6.3"

    }

    // Per-ABI APKs via flavors, not ABI splits: AGP forbids splits
    // together with ndk.abiFilters, and Chaquopy requires abiFilters.
    flavorDimensions += "abi"

    productFlavors {
        create("arm64") {
            dimension = "abi"
            ndk {
                abiFilters += listOf("arm64-v8a")
            }
        }
        create("arm32") {
            dimension = "abi"
            ndk {
                abiFilters += listOf("armeabi-v7a")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    buildFeatures {
        compose = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlin {
        compilerOptions {
            jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
        }
    }
}

// Chaquopy 17 DSL: settings live in the top-level chaquopy block.
// Python 3.11 is deliberate: 3.12+ is 64-bit only in Chaquopy, and
// armeabi-v7a (older 32-bit phones) needs 3.11. The FinderX engine
// passes its full self-test suite on 3.11.
chaquopy {
    defaultConfig {
        version = "3.11"
        pip {
            install("requests==2.32.4")
            install("openpyxl==3.1.5")
            install("PySocks==1.7.1")
        }
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2025.10.00"))
    implementation("androidx.activity:activity-compose:1.11.0")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.documentfile:documentfile:1.0.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.9.4")
    implementation("androidx.work:work-runtime-ktx:2.10.0")
    implementation("com.google.android.material:material:1.13.0")
}
