# Cloyuri Permission Center

The launcher icon, the Security & privacy preference and Settings use the same
Permission Center. Keep the module name, package ID, certificate, permission list
and the existing app-jump activity stable across upgrades. ActivityStarter uses
`org.cloyuri.securitycenter.AppJumpConfirmActivity` for app-jump approval.

The launcher opens one fixed destination in Settings. The UI and policy editors
live in `packages/apps/Settings/src/com/android/settings/security`. The app
information page links directly to the matching package for the current user.
Cross-user requests and automatic permission reviews retain their platform flow.

* AppOps can be browsed by app or by operation. A package-level change takes
  effect for that package only. Permission Center verifies the user, package
  UID and protected-app policy at the time of the write. Runtime permission
  prompts, special access, roles and privacy reporting use Android controllers.
* The autostart setting applies to manifest receivers for locked boot, completed
  boot and a replacement of the app itself. The per-user rule contains both
  package and UID. Manual launches, alarms, jobs, foreground work and messages
  from other apps keep their normal lifecycle. Preloaded system apps are exempt.
* The MiPush page checks the service's origin and signing identity, then links to
  local notification and power controls. See [MiPush](../MiPush/README.md).

For a new integration, test a normal app and a protected app, both permission
views, a package upgrade, removal and reinstall, a second user and an
auto-revoke session. Confirm that the launcher and Settings reach the same UI.
