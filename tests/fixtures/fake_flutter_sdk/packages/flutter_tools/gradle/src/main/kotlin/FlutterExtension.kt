package com.flutter.gradle

open class FlutterExtension {
    /** Sets the compileSdkVersion used by default in Flutter app projects. */
    val compileSdkVersion: Int = 36

    /** Sets the minSdkVersion used by default in Flutter app projects. */
    val minSdkVersion: Int = 24

    /** Sets the targetSdkVersion used by default in Flutter app projects. */
    val targetSdkVersion: Int = 36

    val ndkVersion: String = "27.0.12077973"
}
