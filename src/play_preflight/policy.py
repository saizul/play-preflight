"""Google Play policy data used by the checks.

Policies change. Every entry links the Play Console Help page that describes the
declaration, so the table is easy to review and update.
"""

from __future__ import annotations

from dataclasses import dataclass

# Google Play target API level requirement for new apps and app updates (phone/tablet).
# Since 31 August 2026: Android 16 (API 36). Wear OS and Android Automotive: 35. TV/XR: 34.
# https://developer.android.com/google/play/requirements/target-sdk
DEFAULT_MIN_TARGET_SDK = 36
TARGET_SDK_URL = "https://developer.android.com/google/play/requirements/target-sdk"
FORM_FACTOR_MIN_TARGET = {"phone": 36, "wear": 35, "automotive": 35, "tv": 34, "xr": 34}

P = "android.permission."


@dataclass(frozen=True)
class Declaration:
    key: str
    title: str
    permissions: tuple[str, ...]
    note: str
    url: str


DECLARATIONS: tuple[Declaration, ...] = (
    Declaration(
        "sms-call-log",
        "SMS and Call Log permissions declaration",
        tuple(
            P + x
            for x in (
                "READ_SMS",
                "SEND_SMS",
                "RECEIVE_SMS",
                "RECEIVE_MMS",
                "RECEIVE_WAP_PUSH",
                "WRITE_SMS",
                "READ_CALL_LOG",
                "WRITE_CALL_LOG",
                "PROCESS_OUTGOING_CALLS",
            )
        ),
        "Only allowed for the default SMS/Phone/Assistant handler or a listed exception. "
        "Most apps should use the SMS User Consent or SMS Retriever API instead.",
        "https://support.google.com/googleplay/android-developer/answer/10208820",
    ),
    Declaration(
        "background-location",
        "Location permissions declaration (background location)",
        (P + "ACCESS_BACKGROUND_LOCATION",),
        "Needs a core feature that requires it, an in-app prominent disclosure and a short "
        "video in the declaration.",
        "https://support.google.com/googleplay/android-developer/answer/9799150",
    ),
    Declaration(
        "all-files-access",
        "All files access permission declaration",
        (P + "MANAGE_EXTERNAL_STORAGE",),
        "Only for file managers, backup, antivirus and similar apps. Use the Storage Access "
        "Framework or MediaStore otherwise.",
        "https://support.google.com/googleplay/android-developer/answer/10467955",
    ),
    Declaration(
        "package-visibility",
        "Package visibility (QUERY_ALL_PACKAGES) declaration",
        (P + "QUERY_ALL_PACKAGES",),
        "Replace with targeted <queries> elements unless broad visibility is the core feature.",
        "https://support.google.com/googleplay/android-developer/answer/10158779",
    ),
    Declaration(
        "install-packages",
        "REQUEST_INSTALL_PACKAGES declaration",
        (P + "REQUEST_INSTALL_PACKAGES",),
        "Self-updates and downloading other APKs are not allowed purposes. Remove it if a "
        "library added it (check the merged manifest).",
        "https://support.google.com/googleplay/android-developer/answer/12085295",
    ),
    Declaration(
        "exact-alarm",
        "USE_EXACT_ALARM (alarm/calendar apps only)",
        (P + "USE_EXACT_ALARM",),
        "Restricted to alarm clock and calendar apps. Others should use SCHEDULE_EXACT_ALARM "
        "and handle the user denying it.",
        "https://support.google.com/googleplay/android-developer/answer/9888170",
    ),
    Declaration(
        "full-screen-intent",
        "Full-screen intent permission declaration",
        (P + "USE_FULL_SCREEN_INTENT",),
        "On Android 14+ only calling and alarm apps get it by default; others must declare "
        "it in Play Console or lose it.",
        "https://support.google.com/googleplay/android-developer/answer/13392821",
    ),
    Declaration(
        "photo-video",
        "Photo and video permissions declaration",
        (P + "READ_MEDIA_IMAGES", P + "READ_MEDIA_VIDEO"),
        "Only apps whose core purpose needs broad photo/video access may keep these; others "
        "must use the Android photo picker.",
        "https://support.google.com/googleplay/android-developer/answer/14115180",
    ),
    Declaration(
        "accessibility",
        "Accessibility API declaration",
        (P + "BIND_ACCESSIBILITY_SERVICE",),
        "Requires a prominent disclosure and a declaration of how the AccessibilityService "
        "is used.",
        "https://support.google.com/googleplay/android-developer/answer/10964491",
    ),
    Declaration(
        "vpn-service",
        "VpnService declaration",
        (P + "BIND_VPN_SERVICE",),
        "Only apps whose core functionality is a VPN may use VpnService.",
        "https://support.google.com/googleplay/android-developer/answer/12564964",
    ),
    Declaration(
        "health-connect",
        "Health Connect permissions declaration",
        (),
        "Every android.permission.health.* permission must be declared with its use case.",
        "https://support.google.com/googleplay/android-developer/answer/12991134",
    ),
    Declaration(
        "foreground-service",
        "Foreground service types declaration",
        (),
        "Apps targeting Android 14+ must describe each foreground service type, its "
        "user-visible task and a video in Play Console (App content > Foreground service "
        "permissions).",
        "https://support.google.com/googleplay/android-developer/answer/13392821",
    ),
)

# foregroundServiceType value -> required FOREGROUND_SERVICE_<TYPE> permission (Android 14+).
FGS_TYPE_PERMISSION = {
    "camera": "FOREGROUND_SERVICE_CAMERA",
    "connectedDevice": "FOREGROUND_SERVICE_CONNECTED_DEVICE",
    "dataSync": "FOREGROUND_SERVICE_DATA_SYNC",
    "health": "FOREGROUND_SERVICE_HEALTH",
    "location": "FOREGROUND_SERVICE_LOCATION",
    "mediaPlayback": "FOREGROUND_SERVICE_MEDIA_PLAYBACK",
    "mediaProcessing": "FOREGROUND_SERVICE_MEDIA_PROCESSING",
    "mediaProjection": "FOREGROUND_SERVICE_MEDIA_PROJECTION",
    "microphone": "FOREGROUND_SERVICE_MICROPHONE",
    "phoneCall": "FOREGROUND_SERVICE_PHONE_CALL",
    "remoteMessaging": "FOREGROUND_SERVICE_REMOTE_MESSAGING",
    "shortService": None,
    "specialUse": "FOREGROUND_SERVICE_SPECIAL_USE",
    "systemExempted": "FOREGROUND_SERVICE_SYSTEM_EXEMPTED",
}


def declaration_for(permission: str) -> Declaration | None:
    if permission.startswith("android.permission.health."):
        return next(d for d in DECLARATIONS if d.key == "health-connect")
    if permission.startswith(P + "FOREGROUND_SERVICE_"):
        return next(d for d in DECLARATIONS if d.key == "foreground-service")
    for d in DECLARATIONS:
        if permission in d.permissions:
            return d
    return None
