// SPDX-License-Identifier: Apache-2.0
package org.cloyuri.hardware;

import android.app.ActivityManager;
import android.content.Context;
import android.provider.Settings;

import java.io.IOException;

/** One instance per hardware controller, shared by the provider and restore service. */
public abstract class TouchPollingBackend {
    final String settingKey;

    protected TouchPollingBackend(String settingKey) {
        this.settingKey = settingKey;
    }

    /**
     * Returns the current mode, or null only for controllers without mode readback.
     * Unavailable hardware and failed reads must throw, never return a cached value.
     */
    protected abstract Boolean readHigh() throws Exception;
    protected abstract void writeHigh(boolean enabled) throws Exception;

    private void apply(boolean high) throws Exception {
        writeHigh(high);
        Boolean actual = readHigh();
        if (actual != null && actual != high) {
            throw new IOException("Touch controller did not confirm the requested mode");
        }
    }

    final synchronized boolean request(Context context, int user, String mode) throws Exception {
        if (user != ActivityManager.getCurrentUser()) {
            throw new SecurityException("Touch mode requires the foreground user");
        }
        Boolean actual = readHigh();
        boolean previous = actual != null ? actual : savedHigh(context, user);
        if (mode == null) return previous;
        boolean high = TouchPollingProvider.HIGH.equals(mode);
        try {
            apply(high);
            if (!Settings.System.putIntForUser(context.getContentResolver(), settingKey,
                    high ? 1 : 0, user)) {
                throw new IOException("Could not persist touch mode");
            }
            return high;
        } catch (Exception | LinkageError error) {
            try {
                apply(previous);
            } catch (Exception | LinkageError recovery) {
                if (error != recovery) error.addSuppressed(recovery);
            }
            throw error;
        }
    }

    private boolean savedHigh(Context context, int user) {
        int value = Settings.System.getIntForUser(context.getContentResolver(), settingKey, 0, user);
        if (value != 0 && value != 1) {
            throw new IllegalArgumentException("Invalid saved touch mode");
        }
        return value == 1;
    }

    final synchronized void restore(Context context) throws Exception {
        apply(savedHigh(context, ActivityManager.getCurrentUser()));
    }
}
