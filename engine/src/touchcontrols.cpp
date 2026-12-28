// SPDX-License-Identifier: GPL-2.0-or-later
/*
	This file is part of Speczone 2100, a spectator build of Warzone 2100.

	Warzone 2100 is free software; you can redistribute it and/or modify
	it under the terms of the GNU General Public License as published by
	the Free Software Foundation; either version 2 of the License, or
	(at your option) any later version.

	This program is distributed in the hope that it will be useful,
	but WITHOUT ANY WARRANTY; without even the implied warranty of
	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
	GNU General Public License for more details.
*/
/** \file
 *  Touch gestures: a map-style camera for the battlefield, and mouse emulation for the menus.
 *
 *  On the battlefield:
 *   - drag one finger        move the camera (the ground follows the finger, and glides on release)
 *   - pinch                  zoom
 *   - twist two fingers      rotate
 *   - drag two fingers up/down   tilt
 *   - tap                    click
 *  On the radar and in menus one finger acts as the mouse. Dragging vertically over a list
 *  scrolls it; holding still briefly before dragging gives a real mouse drag.
 *  Holding a finger on a button shows its tooltip without pressing it.
 */

#include "touchcontrols.h"

#include "lib/framework/frame.h"
#include "lib/framework/input.h"
#include "lib/framework/wzapp.h"
#include "lib/framework/fixedpoint.h"
#include "lib/framework/math_ext.h"
#include "lib/framework/trig.h"
#include "lib/widget/widget.h"

#include "display.h"
#include "display3d.h"
#include "hci.h"
#include "ingameop.h"
#include "loop.h"
#include "main.h"
#include "multiplay.h"
#include "radar.h"
#include "warcam.h"

#include <algorithm>
#include <cmath>

bool CoordInRadar(int x, int y); // radar.cpp

namespace
{

constexpr float DRAG_START_DISTANCE = 9.f;      // logical pixels before a touch becomes a drag
constexpr uint32_t HOLD_FOR_DRAG_MS = 150;      // hold this long, then move: a mouse drag even over lists
constexpr uint32_t LONG_PRESS_MS = 650;         // held this long without moving: tooltip only, no click
constexpr float WHEEL_PIXELS_PER_STEP = 20.f;   // ScrollableListWidget moves 20 pixels per wheel step
constexpr float PERSPECTIVE_NEAR = 330.f;       // matches perspectiveZClose in piematrix.cpp
constexpr float MIN_TOUCH_VIEW_DISTANCE = 500.f;
constexpr float MAX_TOUCH_VIEW_DISTANCE = MAXDISTANCE_REPLAY;
constexpr float PINCH_START_RATIO = 0.06f;
constexpr float TWIST_START_DEGREES = 9.f;
constexpr float TILT_START_DISTANCE = 14.f;
constexpr float GLIDE_STOP_SPEED = 12.f;        // pixels per second

enum class Gesture
{
	None,
	Pending,      // one finger down, not yet known what it will become
	MouseDrag,    // left button held
	Scroll,       // scrolling a list
	CameraPan,
	TwoFinger,
	Finished      // ignore everything until all fingers are lifted
};

enum class TwoFingerMode { Undecided, ZoomRotate, Tilt };

struct Finger
{
	bool active = false;
	int64_t id = 0;
	Vector2f start = {0.f, 0.f};
	Vector2f pos = {0.f, 0.f};
};

Finger fingers[2];
Gesture gesture = Gesture::None;
uint32_t downTime = 0;
bool sawFrameSinceDown = false;   // the "widget under the mouse" is refreshed once per frame
bool startedOverRadar = false;
int parkMouseCountdown = 3;         // the mouse starts out mid-screen, where it would bring up a tooltip

// one-finger pan
Vector2f lastPanPos = {0.f, 0.f};
Vector2f panVelocity = {0.f, 0.f};      // pixels per second
Vector2f panSinceFrame = {0.f, 0.f};    // finger movement not yet counted in panVelocity
Vector2f panRemainder = {0.f, 0.f};     // sub-unit world movement carried between events
uint32_t lastPanTime = 0;
bool gliding = false;
uint32_t lastGlideTime = 0;

float scrollRemainder = 0.f;
float lastScrollY = 0.f;

// two fingers
TwoFingerMode twoFingerMode = TwoFingerMode::Undecided;
float startSpan = 1.f, startViewDistance = 0.f, startTwist = 0.f;
float lastTwist = 0.f, twistRemainder = 0.f, tiltRemainder = 0.f;
Vector2f startCentre = {0.f, 0.f}, lastCentre = {0.f, 0.f};

bool inBattlefieldView()
{
	return GetGameMode() == GS_NORMAL && !loop_GetVideoStatus() && !InGameOpUp && !isInGamePopupUp && !bDisplayMultiJoiningStatus;
}

float span() { return std::max(glm::length(fingers[1].pos - fingers[0].pos), 1.f); }
Vector2f centre() { return (fingers[0].pos + fingers[1].pos) * 0.5f; }
float twist()
{
	const Vector2f d = fingers[1].pos - fingers[0].pos;
	return std::atan2(d.y, d.x) * 180.f / static_cast<float>(M_PI);
}
float wrapDegrees(float a)
{
	while (a > 180.f) { a -= 360.f; }
	while (a < -180.f) { a += 360.f; }
	return a;
}

/// Move the camera so that the ground appears to move by `delta` screen pixels.
void panCameraByPixels(Vector2f delta)
{
	// The view frustum spans (screen size / 3) world units at PERSPECTIVE_NEAR.
	const float worldPerPixel = std::max(getViewDistance(), MIN_TOUCH_VIEW_DISTANCE) / (3.f * PERSPECTIVE_NEAR);
	// Looking at the ground at an angle squashes vertical distances. Limit the correction near the horizon.
	const float pitch = static_cast<float>(static_cast<int16_t>(playerPos.r.x)) * static_cast<float>(M_PI) / 32768.f;
	const float squash = std::max(std::abs(std::sin(pitch)), 0.35f);

	const float right = -delta.x * worldPerPixel;
	const float forward = delta.y * worldPerPixel / squash;
	const float yaw = static_cast<float>(-playerPos.r.y) * static_cast<float>(M_PI) / 32768.f;

	// Same axes as handleCameraScrolling()
	panRemainder.x += std::cos(yaw) * right + std::sin(yaw) * forward;
	panRemainder.y += std::sin(yaw) * right - std::cos(yaw) * forward;

	const int dx = static_cast<int>(panRemainder.x);
	const int dz = static_cast<int>(panRemainder.y);
	panRemainder.x -= dx;
	panRemainder.y -= dz;
	if (dx == 0 && dz == 0)
	{
		return;
	}
	setWarCamActive(false); // the viewer is steering: stop following any unit
	playerPos.p.x += dx;
	playerPos.p.z += dz;
	if (CheckScrollLimits())
	{
		panRemainder = {0.f, 0.f};
	}
}

void rotateCameraByDegrees(float degrees)
{
	twistRemainder += degrees * (65536.f / 360.f);
	const int step = static_cast<int>(twistRemainder);
	twistRemainder -= step;
	if (step != 0)
	{
		playerPos.r.y += step;
		Vector3i rotation(playerPos.r.x, playerPos.r.y, playerPos.r.z);
		camInformOfRotation(&rotation);
	}
}

void tiltCameraByPixels(float pixels)
{
	tiltRemainder += pixels * 0.22f * (65536.f / 360.f);
	const int step = static_cast<int>(tiltRemainder);
	tiltRemainder -= step;
	if (step != 0)
	{
		playerPos.r.x = glm::clamp<int>(playerPos.r.x + step, DEG(360 + MIN_PLAYER_X_ANGLE), DEG(360 + MAX_PLAYER_X_ANGLE));
		Vector3i rotation(playerPos.r.x, playerPos.r.y, playerPos.r.z);
		camInformOfRotation(&rotation);
	}
}

void beginMouseDrag()
{
	gesture = Gesture::MouseDrag;
	wzInjectMouseMotion(fingers[0].start.x, fingers[0].start.y);
	wzInjectMouseButton(MOUSE_LMB, true);
	wzInjectMouseMotion(fingers[0].pos.x, fingers[0].pos.y);
}

void beginTwoFinger()
{
	if (gesture == Gesture::MouseDrag)
	{
		wzInjectMouseButton(MOUSE_LMB, false);
	}
	if (!inBattlefieldView() || startedOverRadar)
	{
		gesture = Gesture::Finished;
		return;
	}
	gesture = Gesture::TwoFinger;
	gliding = false;
	twoFingerMode = TwoFingerMode::Undecided;
	startSpan = span();
	startViewDistance = getViewDistance();
	startTwist = lastTwist = twist();
	startCentre = lastCentre = centre();
	twistRemainder = tiltRemainder = 0.f;
}

void updateTwoFinger()
{
	const Vector2f nowCentre = centre();
	const float nowTwist = twist();

	if (twoFingerMode == TwoFingerMode::Undecided)
	{
		const Vector2f move0 = fingers[0].pos - fingers[0].start;
		const Vector2f move1 = fingers[1].pos - fingers[1].start;
		const bool sameVerticalDirection = move0.y * move1.y > 0.f
			&& std::abs(move0.y) > std::abs(move0.x) && std::abs(move1.y) > std::abs(move1.x);
		if (std::abs(span() / startSpan - 1.f) > PINCH_START_RATIO || std::abs(wrapDegrees(nowTwist - startTwist)) > TWIST_START_DEGREES)
		{
			twoFingerMode = TwoFingerMode::ZoomRotate;
			// Start from here, so that reaching the threshold does not cause a jump
			startSpan = span();
			startViewDistance = getViewDistance();
		}
		else if (sameVerticalDirection && std::abs(nowCentre.y - startCentre.y) > TILT_START_DISTANCE)
		{
			twoFingerMode = TwoFingerMode::Tilt;
		}
		lastTwist = nowTwist;
		lastCentre = nowCentre;
		return;
	}

	if (twoFingerMode == TwoFingerMode::ZoomRotate)
	{
		const float target = glm::clamp(startViewDistance * startSpan / span(), MIN_TOUCH_VIEW_DISTANCE, MAX_TOUCH_VIEW_DISTANCE);
		setViewDistance(target);
		rotateCameraByDegrees(wrapDegrees(nowTwist - lastTwist));
		panCameraByPixels(nowCentre - lastCentre);
	}
	else
	{
		tiltCameraByPixels(nowCentre.y - lastCentre.y);
	}
	lastTwist = nowTwist;
	lastCentre = nowCentre;
}

/// One finger has moved far enough to be a drag: decide which kind.
void decideDrag(uint32_t now)
{
	const Vector2f moved = fingers[0].pos - fingers[0].start;

	if (startedOverRadar)
	{
		beginMouseDrag();
		return;
	}
	if (inBattlefieldView() && !(psWScreen && isMouseOverSomeWidget(psWScreen)))
	{
		gesture = Gesture::CameraPan;
		lastPanPos = fingers[0].pos;
		lastPanTime = now;
		panVelocity = {0.f, 0.f};
		panSinceFrame = {0.f, 0.f};
		lastGlideTime = now;
		panRemainder = {0.f, 0.f};
		return;
	}
	if (now - downTime < HOLD_FOR_DRAG_MS && std::abs(moved.y) > std::abs(moved.x))
	{
		gesture = Gesture::Scroll;
		scrollRemainder = 0.f;
		lastScrollY = fingers[0].pos.y;
		return;
	}
	beginMouseDrag();
}

void fingerDown(const WzTouchPoint& point, uint32_t now)
{
	gliding = false;
	parkMouseCountdown = 0;

	if (!fingers[0].active)
	{
		if (gesture == Gesture::Finished)
		{
			return; // still waiting for the other finger of a finished gesture to lift
		}
		fingers[0].active = true;
		fingers[0].id = point.id;
		fingers[0].start = fingers[0].pos = Vector2f(point.x, point.y);
		gesture = Gesture::Pending;
		downTime = now;
		sawFrameSinceDown = false;
		wzInjectMouseMotion(point.x, point.y); // hover: highlights whatever is under the finger
		startedOverRadar = GetGameMode() == GS_NORMAL && radarVisible() && CoordInRadar(static_cast<int>(point.x), static_cast<int>(point.y));
		return;
	}
	if (!fingers[1].active)
	{
		fingers[1].active = true;
		fingers[1].id = point.id;
		fingers[1].start = fingers[1].pos = Vector2f(point.x, point.y);
		fingers[0].start = fingers[0].pos;
		beginTwoFinger();
	}
}

void fingerMove(const WzTouchPoint& point, uint32_t now)
{
	Finger* finger = nullptr;
	for (auto& candidate : fingers)
	{
		if (candidate.active && candidate.id == point.id) { finger = &candidate; }
	}
	if (finger == nullptr)
	{
		return;
	}
	finger->pos = Vector2f(point.x, point.y);

	switch (gesture)
	{
	case Gesture::Pending:
		if (sawFrameSinceDown && glm::length(fingers[0].pos - fingers[0].start) > DRAG_START_DISTANCE)
		{
			decideDrag(now);
		}
		break;
	case Gesture::MouseDrag:
		wzInjectMouseMotion(point.x, point.y);
		break;
	case Gesture::Scroll:
		{
			scrollRemainder += (point.y - lastScrollY) / WHEEL_PIXELS_PER_STEP;
			lastScrollY = point.y;
			const int steps = static_cast<int>(scrollRemainder);
			if (steps != 0)
			{
				scrollRemainder -= steps;
				wzInjectScroll(steps);
			}
			break;
		}
	case Gesture::CameraPan:
		{
			if (!inBattlefieldView())
			{
				gesture = Gesture::Finished;
				break;
			}
			const Vector2f delta = fingers[0].pos - lastPanPos;
			lastPanPos = fingers[0].pos;
			lastPanTime = now;
			panSinceFrame += delta;
			panCameraByPixels(delta);
			break;
		}
	case Gesture::TwoFinger:
		if (!inBattlefieldView())
		{
			gesture = Gesture::Finished;
			break;
		}
		updateTwoFinger();
		break;
	case Gesture::None:
	case Gesture::Finished:
		break;
	}
}

void fingerUp(const WzTouchPoint& point, uint32_t now, bool cancelled)
{
	int index = -1;
	for (int i = 0; i < 2; ++i)
	{
		if (fingers[i].active && fingers[i].id == point.id) { index = i; }
	}
	if (index < 0)
	{
		return;
	}
	fingers[index].active = false;

	switch (gesture)
	{
	case Gesture::Pending:
		if (!cancelled && now - downTime < LONG_PRESS_MS)
		{
			wzInjectMouseMotion(fingers[0].start.x, fingers[0].start.y);
			wzInjectMouseButton(MOUSE_LMB, true);
			wzInjectMouseButton(MOUSE_LMB, false);
		}
		break;
	case Gesture::MouseDrag:
		wzInjectMouseMotion(point.x, point.y);
		wzInjectMouseButton(MOUSE_LMB, false);
		break;
	case Gesture::CameraPan:
		if (!cancelled && now - lastPanTime < 60 && glm::length(panVelocity) > 10 * GLIDE_STOP_SPEED)
		{
			gliding = true;
			lastGlideTime = now;
		}
		break;
	default:
		break;
	}

	if (fingers[0].active || fingers[1].active)
	{
		gesture = Gesture::Finished;
		return;
	}
	gesture = Gesture::None;
	startedOverRadar = false;
	parkMouseCountdown = 3; // let the click be handled before the pointer moves away
}

void onTouch(WzTouchPhase phase, const WzTouchPoint& point)
{
	const uint32_t now = wzGetTicks();
	switch (phase)
	{
	case WzTouchPhase::Down: fingerDown(point, now); break;
	case WzTouchPhase::Move: fingerMove(point, now); break;
	case WzTouchPhase::Up: fingerUp(point, now, false); break;
	case WzTouchPhase::Cancel: fingerUp(point, now, true); break;
	}
	// If one of two fingers lifts first, the remaining one must not start a new gesture
	if (!fingers[0].active && !fingers[1].active && gesture == Gesture::Finished)
	{
		gesture = Gesture::None;
	}
}

} // namespace

void touchControlsInitialise()
{
	wzSetTouchHandler(onTouch);
}

void touchControlsFrame()
{
	const uint32_t now = wzGetTicks();

	if (gesture == Gesture::Pending)
	{
		if (sawFrameSinceDown && glm::length(fingers[0].pos - fingers[0].start) > DRAG_START_DISTANCE)
		{
			decideDrag(now); // the finger moved before the first frame could tell what is under it
		}
		sawFrameSinceDown = true;
	}

	if (parkMouseCountdown > 0 && --parkMouseCountdown == 0)
	{
		wzInjectMouseMotion(0.f, 0.f); // otherwise the last button touched keeps its highlight and tooltip
	}

	if (gesture == Gesture::CameraPan)
	{
		// Several movements can arrive at once, so speed is only meaningful from frame to frame
		const float seconds = std::max<uint32_t>(now - lastGlideTime, 1) / 1000.f;
		lastGlideTime = now;
		panVelocity = panVelocity * 0.5f + (panSinceFrame / seconds) * 0.5f;
		panSinceFrame = {0.f, 0.f};
	}

	if (gliding)
	{
		if (!inBattlefieldView())
		{
			gliding = false;
			return;
		}
		const float seconds = std::min((now - lastGlideTime) / 1000.f, 0.1f);
		lastGlideTime = now;
		panCameraByPixels(panVelocity * seconds);
		panVelocity *= std::exp(-6.f * seconds);
		gliding = glm::length(panVelocity) > GLIDE_STOP_SPEED;
	}
}
