package org.cloyuri.securitycenter;
import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
public class SecurityCenterActivity extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        Intent intent = new Intent(android.provider.Settings.ACTION_SECURITY_SETTINGS);
        startActivity(intent);
        finish();
    }
}
