// SPDX-License-Identifier: Apache-2.0
package org.cloyuri.hardware;

import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.database.ContentObserver;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.UserHandle;
import android.provider.Settings;
import android.util.Log;

/** Restores the active user's choice after boot, screen wake or a user switch. */
public abstract class TouchPollingRestoreService extends Service {
    private Handler mWorker;
    private ContentObserver mObserver;
    private final Runnable mRestore = () -> {
        try {
            backend().restore(this);
        } catch (Exception | LinkageError error) {
            Log.w("TouchPolling", "Failed to restore touch mode", error);
        }
    };
    private final BroadcastReceiver mReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            scheduleRestore();
        }
    };

    protected abstract TouchPollingBackend backend();

    private void scheduleRestore() {
        mWorker.removeCallbacks(mRestore);
        mWorker.post(mRestore);
    }

    @Override
    public final void onCreate() {
        super.onCreate();
        HandlerThread thread = new HandlerThread("TouchPolling");
        thread.start();
        mWorker = new Handler(thread.getLooper());
        mObserver = new ContentObserver(mWorker) {
            @Override
            public void onChange(boolean selfChange) {
                scheduleRestore();
            }
        };
        getContentResolver().registerContentObserver(Settings.System.getUriFor(backend().settingKey),
                false, mObserver, UserHandle.USER_ALL);
        IntentFilter filter = new IntentFilter(Intent.ACTION_SCREEN_ON);
        filter.addAction(Intent.ACTION_USER_SWITCHED);
        registerReceiver(mReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
    }

    @Override
    public final int onStartCommand(Intent intent, int flags, int startId) {
        scheduleRestore();
        return START_STICKY;
    }

    @Override
    public final void onDestroy() {
        unregisterReceiver(mReceiver);
        getContentResolver().unregisterContentObserver(mObserver);
        mWorker.removeCallbacksAndMessages(null);
        mWorker.getLooper().quitSafely();
        super.onDestroy();
    }

    @Override
    public final IBinder onBind(Intent intent) {
        return null;
    }
}
