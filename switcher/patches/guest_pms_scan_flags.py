"""Prevent NPE in InstallPackageHelper.adjustScanFlags and handle Lights HAL errors.

1. InstallPackageHelper.adjustScanFlags:
   When scanning early system packages, getPackageLPr("android") returns null before
   the platform framework-res is registered. Invoking getSigningDetails() on null crashes
   system_server with NullPointerException. This patch adds a null check (if-eqz v1, :cond_skip).

2. LightsService$LightImpl.setLightUnchecked:
   MediaTek ILights HAL returns -7 ServiceSpecificException when setting backlight, which is a
   RuntimeException escaping the AOSP RemoteException catch block and killing android.display thread.
   This patch widens the catch block to Ljava/lang/Exception;.

Usage: guest_pms_scan_flags.py <apktool decoded services.jar dir>
"""
import os
import re
import sys


def patch_install_package_helper(root):
    rel = os.path.join("com", "android", "server", "pm", "InstallPackageHelper.smali")
    hits = [d for d in sorted(os.listdir(root)) if d.startswith("smali") and os.path.isfile(os.path.join(root, d, rel))]
    if not hits:
        print("InstallPackageHelper.smali not found, skipping", file=sys.stderr)
        return
    p = os.path.join(root, hits[0], rel)
    t = open(p, encoding="utf-8").read()

    # Pattern: getPackageLPr("android") followed by getSigningDetails
    # We want to ensure if-eqz <reg>, :cond_1 (or next label)
    pattern = re.compile(
        r'(const-string (v\d+), "android"\s*\n\s*'
        r'invoke-virtual \{v\d+, \2\}, Lcom/android/server/pm/Settings;->getPackageLPr\(Ljava/lang/String;\)Lcom/android/server/pm/PackageSetting;\s*\n\s*'
        r'move-result-object (v\d+)\s*\n)'
        r'(\s*(?:if-nez \3, :(\w+)\s*\n)?)'
        r'(\s*(?:\.line \d+\s*\n)?\s*(?:\.local \3, [^\n]+\s*\n)?\s*'
        r'invoke-virtual \{\3\}, Lcom/android/server/pm/PackageSetting;->getSigningDetails\(\))'
    )

    m = pattern.search(t)
    if m:
        prefix = m.group(1)
        reg = m.group(3)
        rest = m.group(5)
        # Find the exit condition label :cond_...
        # Look ahead for monitor-exit or label after compareSignatures
        target_label = "cond_1"
        match_label = re.search(r'compareSignatures[^\n]+\s*\n\s*move-result [^\n]+\s*\n\s*if-eqz [^\n]+, :(\w+)', t[m.end():])
        if match_label:
            target_label = match_label.group(1)
        
        replacement = f"{prefix}    if-eqz {reg}, :{target_label}\n\n{rest}"
        t = t[:m.start()] + replacement + t[m.end():]
        open(p, "w", encoding="utf-8").write(t)
        print(f"guest_pms_scan_flags: patched {hits[0]}/{rel} (null check on platformPkgSetting)")


def patch_lights_service(root):
    rel = os.path.join("com", "android", "server", "lights", "LightsService$LightImpl.smali")
    hits = [d for d in sorted(os.listdir(root)) if d.startswith("smali") and os.path.isfile(os.path.join(root, d, rel))]
    if not hits:
        print("LightsService$LightImpl.smali not found, skipping", file=sys.stderr)
        return
    p = os.path.join(root, hits[0], rel)
    t = open(p, encoding="utf-8").read()

    # In setLightUnchecked, replace catch RemoteException with Exception
    t_new = re.sub(
        r'\.catch Landroid/os/RemoteException; (\{:[^}]+ .. :[^}]+\} :[^\n]+)',
        r'.catch Ljava/lang/Exception; \1',
        t
    )
    if t != t_new:
        open(p, "w", encoding="utf-8").write(t_new)
        print(f"guest_pms_scan_flags: patched {hits[0]}/{rel} (widened catch block to Exception)")


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: guest_pms_scan_flags.py <apktool decoded services.jar dir>")
    root = sys.argv[1]
    patch_install_package_helper(root)
    patch_lights_service(root)


if __name__ == "__main__":
    main()
