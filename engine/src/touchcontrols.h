// SPDX-License-Identifier: GPL-2.0-or-later
/*
	This file is part of Speczone 2100, a spectator build of Warzone 2100.

	Warzone 2100 is free software; you can redistribute it and/or modify
	it under the terms of the GNU General Public License as published by
	the Free Software Foundation; either version 2 of the License, or
	(at your option) any later version.
*/
/** \file
 *  Touch gestures: a map-style camera for the battlefield, and mouse emulation for the menus.
 */
#pragma once

/// Start receiving touch events from the window backend.
void touchControlsInitialise();

/// Call once per frame, whatever the game is doing (menus included).
void touchControlsFrame();
