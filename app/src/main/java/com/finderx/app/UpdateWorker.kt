package com.finderx.app

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

/**
 * Background update check: every few hours, even while the app is
 * closed, look for a newer FinderX and post the update notification
 * (once per version - Updater.notifyUpdate guards repeats). Tapping
 * the notification opens the app straight into the update sheet.
 */
class UpdateCheckWorker(
    context: Context,
    params: WorkerParameters,
) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        return try {
            val info = Updater.check(applicationContext)
            if (info != null) {
                Updater.notifyUpdate(applicationContext, info)
            }
            Result.success()
        } catch (e: Exception) {
            // Offline or GitHub unreachable - try again next window.
            Result.retry()
        }
    }

    companion object {
        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<UpdateCheckWorker>(
                6, TimeUnit.HOURS,
            )
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "finderx-update-check",
                ExistingPeriodicWorkPolicy.KEEP,
                request,
            )
        }
    }
}
