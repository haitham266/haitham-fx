package com.haitham.traderintelligence.ui

import androidx.compose.runtime.Composable
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.compose.viewModel
import com.haitham.traderintelligence.AppContainer
import com.haitham.traderintelligence.TraderApp

@Composable
inline fun <reified VM : ViewModel> appViewModel(key: String? = null, crossinline factory: (AppContainer) -> VM): VM {
    val app = LocalContext.current.applicationContext as TraderApp
    return viewModel(key = key, factory = object : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T = factory(app.container) as T
    })
}
