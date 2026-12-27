// SPDX-License-Identifier: Apache-2.0
package org.cloyuri.hardware;

import android.Manifest;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.os.Binder;
import android.os.Bundle;
import android.os.Process;
import android.os.UserHandle;
import android.util.Log;

/** System Settings reads with a null argument and writes only the two declared modes. */
public abstract class TouchPollingProvider extends ContentProvider {
    public static final String AUTHORITY = "org.cloyuri.device.touch.settings";
    public static final String METHOD = "pollingMode";
    public static final String KEY_MODE = "mode";
    public static final String AUTO = "0";
    public static final String HIGH = "1";

    protected abstract TouchPollingBackend backend();

    public static boolean isMode(String mode) {
        return AUTO.equals(mode) || HIGH.equals(mode);
    }

    @Override
    public final boolean onCreate() {
        return true;
    }

    @Override
    public final Bundle call(String method, String arg, Bundle extras) {
        int uid = Binder.getCallingUid();
        if (UserHandle.getAppId(uid) != Process.SYSTEM_UID) {
            throw new SecurityException("Only system Settings may access touch mode");
        }
        Context context = requireContext();
        context.enforceCallingOrSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS,
                "Touch mode requires WRITE_SECURE_SETTINGS");
        if (!METHOD.equals(method) || (arg != null && !isMode(arg))) return Bundle.EMPTY;

        long token = Binder.clearCallingIdentity();
        try {
            boolean high = backend().request(context, UserHandle.getUserId(uid), arg);
            Bundle result = new Bundle();
            result.putString(KEY_MODE, high ? HIGH : AUTO);
            return result;
        } catch (Exception | LinkageError error) {
            Log.w("TouchPolling", "Touch controller unavailable", error);
            return Bundle.EMPTY;
        } finally {
            Binder.restoreCallingIdentity(token);
        }
    }

    @Override
    public final String getType(Uri uri) {
        return null;
    }

    @Override
    public final Cursor query(Uri uri, String[] columns, String where, String[] args, String order) {
        throw new UnsupportedOperationException();
    }

    @Override
    public final Uri insert(Uri uri, ContentValues values) {
        throw new UnsupportedOperationException();
    }

    @Override
    public final int delete(Uri uri, String where, String[] args) {
        throw new UnsupportedOperationException();
    }

    @Override
    public final int update(Uri uri, ContentValues values, String where, String[] args) {
        throw new UnsupportedOperationException();
    }
}
