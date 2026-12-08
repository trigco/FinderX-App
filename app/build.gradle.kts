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
        versionCode = 1
        versionName = "6.0.39"

        ndk {
            abiFilters += listOf("arm64-v8a", "armeabi-v7a")
        }
    }

    splits {
        abi {
            isEnable = true
            reset()
            include("arm64-v8a", "armeabi-v7a")
            isUniversalApk = false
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
    kotlinOptions {
        jvmTarget = "17"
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
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.9.4")
}
