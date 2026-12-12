package com.faflow.teacher

import android.app.Application
import com.faflow.teacher.data.local.TokenStore
import com.faflow.teacher.data.remote.FaflowApiService
import com.faflow.teacher.data.remote.NetworkClient
import com.faflow.teacher.data.repository.AuthRepository
import com.faflow.teacher.data.repository.TeacherRepository

class AppContainer(application: Application) {
    val tokenStore = TokenStore(application)
    val apiService: FaflowApiService = NetworkClient.createApiService(tokenStore)
    val authRepository = AuthRepository(apiService, tokenStore)
    val teacherRepository = TeacherRepository(apiService)
}

class FaflowApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}
