plugins {
  alias(libs.plugins.android.application)
  alias(libs.plugins.compose.compiler)
  alias(libs.plugins.kotlin.serialization)
}

val configuredApiBaseUrl = providers.gradleProperty("FAFLOW_API_BASE_URL")
  .orElse(providers.environmentVariable("FAFLOW_API_BASE_URL"))
  .orNull
val configuredVersionCode = providers.gradleProperty("FAFLOW_VERSION_CODE").orNull?.toIntOrNull() ?: 1
val configuredVersionName = providers.gradleProperty("FAFLOW_VERSION_NAME").orNull ?: "1.0"

val releaseSigningStoreFile = providers.environmentVariable("FAFLOW_RELEASE_STORE_FILE").orNull
val releaseSigningStorePassword = providers.environmentVariable("FAFLOW_RELEASE_STORE_PASSWORD").orNull
val releaseSigningKeyAlias = providers.environmentVariable("FAFLOW_RELEASE_KEY_ALIAS").orNull
val releaseSigningKeyPassword = providers.environmentVariable("FAFLOW_RELEASE_KEY_PASSWORD").orNull
val hasReleaseSigning = listOf(
  releaseSigningStoreFile,
  releaseSigningStorePassword,
  releaseSigningKeyAlias,
  releaseSigningKeyPassword,
).all { !it.isNullOrBlank() }

android {
  namespace = "com.faflow.teacher"
  compileSdk = 36
  defaultConfig {
    applicationId = "com.faflow.teacher"
    minSdk = 26
    targetSdk = 36
    versionCode = configuredVersionCode
    versionName = configuredVersionName
    buildConfigField("String", "DEFAULT_BASE_URL", "\"http://10.0.2.2:8000/api/\"")
  }

  buildTypes {
    debug {
      applicationIdSuffix = ".debug"
      versionNameSuffix = "-debug"
    }
    release {
      isMinifyEnabled = true
      isShrinkResources = true
      buildConfigField("String", "DEFAULT_BASE_URL", "\"${configuredApiBaseUrl.orEmpty()}\"")
      if (!configuredApiBaseUrl.isNullOrBlank()) {
        require(configuredApiBaseUrl.startsWith("https://", ignoreCase = true)) {
          "FAFLOW_API_BASE_URL must use HTTPS for release builds."
        }
      }
      if (hasReleaseSigning) {
        signingConfig = signingConfigs.create("release") {
          storeFile = file(releaseSigningStoreFile!!)
          storePassword = releaseSigningStorePassword
          keyAlias = releaseSigningKeyAlias
          keyPassword = releaseSigningKeyPassword
        }
      }
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
    }
  }
  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
  }
  buildFeatures {
    compose = true
    aidl = false
    buildConfig = true
    shaders = false
  }

  packaging {
    resources {
      excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
  }
}

gradle.taskGraph.whenReady {
  val isReleaseBuild = allTasks.any { task ->
    task.project == project && task.name.contains("release", ignoreCase = true)
  }
  if (isReleaseBuild) {
    require(!configuredApiBaseUrl.isNullOrBlank()) {
      "Set FAFLOW_API_BASE_URL to the production HTTPS endpoint before building a release."
    }
    require(hasReleaseSigning) {
      "Set FAFLOW_RELEASE_STORE_FILE, FAFLOW_RELEASE_STORE_PASSWORD, FAFLOW_RELEASE_KEY_ALIAS, and FAFLOW_RELEASE_KEY_PASSWORD before building a release."
    }
  }
}

kotlin {
  jvmToolchain(17)
}

dependencies {
  val composeBom = platform(libs.androidx.compose.bom)
  implementation(composeBom)
  androidTestImplementation(composeBom)

  // Core Android dependencies
  implementation(libs.androidx.core.ktx)
  implementation(libs.androidx.lifecycle.runtime.ktx)
  implementation(libs.androidx.activity.compose)

  // Arch Components
  implementation(libs.androidx.lifecycle.runtime.compose)
  implementation(libs.androidx.lifecycle.viewmodel.compose)

  // Compose
  implementation(libs.androidx.compose.ui)
  implementation(libs.androidx.compose.ui.tooling.preview)
  implementation(libs.androidx.compose.material3)
  implementation(libs.androidx.compose.material.icons.extended)

  // Networking & Serialization
  implementation(libs.retrofit)
  implementation(libs.retrofit.kotlinx.serialization)
  implementation(libs.okhttp)
  implementation(libs.okhttp.logging)
  implementation(libs.kotlinx.serialization.json)

  // Secure token storage
  implementation(libs.androidx.security.crypto)
  // Tooling
  debugImplementation(libs.androidx.compose.ui.tooling)
  // Instrumented tests
  androidTestImplementation(libs.androidx.compose.ui.test.junit4)
  debugImplementation(libs.androidx.compose.ui.test.manifest)

  // Local tests: jUnit, coroutines, Android runner
  testImplementation(libs.junit)
  testImplementation(libs.kotlinx.coroutines.test)

  // Instrumented tests: jUnit rules and runners
  androidTestImplementation(libs.androidx.test.core)
  androidTestImplementation(libs.androidx.test.ext.junit)
  androidTestImplementation(libs.androidx.test.runner)
  androidTestImplementation(libs.androidx.test.espresso.core)

  // Navigation
  implementation(libs.androidx.navigation3.ui)
  implementation(libs.androidx.navigation3.runtime)
  implementation(libs.androidx.lifecycle.viewmodel.navigation3)
}
