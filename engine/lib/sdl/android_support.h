// SPDX-License-Identifier: GPL-2.0-or-later
/** \file
 *  Android glue, see android_support.cpp. Part of Speczone 2100.
 */
#pragma once

#include "lib/framework/frame.h"

#if defined(WZ_OS_ANDROID)

#include <string>

/// Must run before SDL initialises its video subsystem.
void wzAndroidPreInit();
/// Call once per pass of the main event loop.
void wzAndroidFrame();

void* wzAndroidGetJNIEnv();
void* wzAndroidGetActivity();
/// The app's private files directory, without a trailing slash.
std::string wzAndroidGetInternalStoragePath();
/// While connected, a foreground service keeps Android from suspending the app. Cheap to call every frame.
void wzAndroidSetConnectedToGame(bool connected);
/// Sends the game's log to logcat.
void wzAndroidLogCallback(void** data, const char* outputBuffer, code_part part);

#endif
