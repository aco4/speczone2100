// SPDX-License-Identifier: GPL-2.0-or-later
/*
	This file is part of Speczone 2100, a spectator build of Warzone 2100.

	Warzone 2100 is free software; you can redistribute it and/or modify
	it under the terms of the GNU General Public License as published by
	the Free Software Foundation; either version 2 of the License, or
	(at your option) any later version.
*/
/** \file
 *  Android glue: storage paths, logcat output, and staying in a match while the app is in the background.
 *
 *  A running match cannot be rejoined, so leaving the app for a moment must not stop the game loop.
 *  SDL is told not to block while paused, and the GL context is kept current without a window surface
 *  so that the engine (including level loading) carries on as normal until the window returns.
 */

#include "lib/framework/frame.h"
#include "lib/framework/wzapp.h"
#include "android_support.h"

#if defined(WZ_OS_ANDROID)

#include <SDL3/SDL.h>
#include <SDL3/SDL_system.h>
#include <EGL/egl.h>
#include <jni.h>
#include <android/log.h>
#include <atomic>

static std::atomic<bool> inBackground(false);
static bool surfacelessCurrent = false;
static EGLDisplay savedDisplay = EGL_NO_DISPLAY;
static EGLContext savedContext = EGL_NO_CONTEXT;

void* wzAndroidGetJNIEnv() { return SDL_GetAndroidJNIEnv(); }
void* wzAndroidGetActivity() { return SDL_GetAndroidActivity(); }

std::string wzAndroidGetInternalStoragePath()
{
	const char* path = SDL_GetAndroidInternalStoragePath();
	return (path != nullptr) ? std::string(path) : std::string();
}

void wzAndroidLogCallback(void**, const char* outputBuffer, code_part part)
{
	int priority = ANDROID_LOG_INFO;
	if (part == LOG_ERROR) { priority = ANDROID_LOG_ERROR; }
	else if (part == LOG_FATAL) { priority = ANDROID_LOG_FATAL; }
	else if (part == LOG_WARNING) { priority = ANDROID_LOG_WARN; }
	__android_log_write(priority, "Speczone", outputBuffer);
}

bool wzIsInBackground()
{
	return inBackground.load();
}

// Called synchronously by SDL, on the main thread, as it handles the activity's pause and resume.
static bool SDLCALL lifecycleWatch(void*, SDL_Event* event)
{
	switch (event->type)
	{
	case SDL_EVENT_WILL_ENTER_BACKGROUND:
		// SDL is about to detach the GL context from the window: remember it while it is still current
		savedDisplay = eglGetCurrentDisplay();
		savedContext = eglGetCurrentContext();
		inBackground = true;
		break;
	case SDL_EVENT_WILL_ENTER_FOREGROUND:
		// Hand the context back, so that SDL can attach it to the window's new surface
		if (surfacelessCurrent)
		{
			eglMakeCurrent(savedDisplay, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
			surfacelessCurrent = false;
		}
		break;
	case SDL_EVENT_DID_ENTER_FOREGROUND:
		inBackground = false;
		break;
	default:
		break;
	}
	return true;
}

void wzAndroidPreInit()
{
	SDL_SetHint(SDL_HINT_ANDROID_BLOCK_ON_PAUSE, "0");
	SDL_SetHint(SDL_HINT_ORIENTATIONS, "LandscapeLeft LandscapeRight");
	SDL_SetHint(SDL_HINT_ANDROID_TRAP_BACK_BUTTON, "1"); // Back opens the game menu, like Escape
	SDL_SetHint(SDL_HINT_TOUCH_MOUSE_EVENTS, "0");       // touchcontrols.cpp decides what touches mean
	SDL_SetHint(SDL_HINT_MOUSE_TOUCH_EVENTS, "0");
	SDL_AddEventWatch(lifecycleWatch, nullptr);
}

void wzAndroidSetConnectedToGame(bool connected)
{
	static bool current = false;
	if (connected == current)
	{
		return;
	}
	current = connected;

	JNIEnv* env = static_cast<JNIEnv*>(SDL_GetAndroidJNIEnv());
	jobject activity = static_cast<jobject>(SDL_GetAndroidActivity());
	if (env == nullptr || activity == nullptr)
	{
		return;
	}
	jclass activityClass = env->GetObjectClass(activity);
	jmethodID method = env->GetMethodID(activityClass, "setConnectedToGame", "(Z)V");
	if (method != nullptr)
	{
		env->CallVoidMethod(activity, method, static_cast<jboolean>(connected));
	}
	if (env->ExceptionCheck())
	{
		env->ExceptionDescribe();
		env->ExceptionClear();
	}
	env->DeleteLocalRef(activityClass);
	env->DeleteLocalRef(activity);
}

void wzAndroidFrame()
{
	if (inBackground && !surfacelessCurrent && savedContext != EGL_NO_CONTEXT && eglGetCurrentContext() == EGL_NO_CONTEXT)
	{
		if (eglMakeCurrent(savedDisplay, EGL_NO_SURFACE, EGL_NO_SURFACE, savedContext))
		{
			surfacelessCurrent = true;
		}
		else
		{
			debug(LOG_ERROR, "Could not keep the graphics context while in the background: 0x%x", static_cast<unsigned>(eglGetError()));
			savedContext = EGL_NO_CONTEXT; // don't retry every frame
		}
	}
}

#endif // defined(WZ_OS_ANDROID)
