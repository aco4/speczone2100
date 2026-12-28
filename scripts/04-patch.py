#!/usr/bin/env python3
"""Turn a clean Warzone 2100 4.7.0 tree into the Speczone 2100 engine.

Usage: 04-patch.py <warzone2100 tree> <speczone2100/engine>

Every edit names text that must occur exactly once in the 4.7.0 source; anything else stops the
script before a single file is written. Nothing here may touch the game simulation, the network
protocol or the game data: a spectator that behaves differently from the host desynchronises.
"""
import os
import shutil
import subprocess
import sys

tree, overlay = sys.argv[1], sys.argv[2]
pending = {}
GNS = '3rdparty/GameNetworkingSockets/'
SUBMODULE_FILES = [GNS + 'CMakeLists.txt', GNS + 'src/CMakeLists.txt', GNS + 'src/tier0/dbg.cpp', GNS + 'src/tier1/netadr.cpp']


def load(path):
    if path not in pending:
        source = os.path.join(tree, path)
        if path in SUBMODULE_FILES:
            # git does not track these files here, so keep the original next to the patched one
            if not os.path.exists(source + '.orig'):
                shutil.copyfile(source, source + '.orig')
            with open(source + '.orig', encoding='utf-8', newline='') as f:
                pending[path] = f.read()
        else:
            # Always from the release itself, so this script can be re-run
            pending[path] = subprocess.run(['git', '-C', tree, 'show', '4.7.0:' + path], check=True,
                                           stdout=subprocess.PIPE).stdout.decode('utf-8')
    return pending[path]


def write_if_changed(path, data):
    """Leaves the timestamp of unchanged files alone, so that only what is needed gets recompiled."""
    if os.path.exists(path):
        with open(path, 'rb') as f:
            if f.read() == data:
                return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)
    return True


def edit(path, old, new, count=1):
    text = load(path)
    found = text.count(old)
    if found != count:
        sys.exit(f'{path}: expected {count} match(es), found {found}, for:\n{old}')
    pending[path] = text.replace(old, new)


def before(path, anchor, extra):
    edit(path, anchor, extra + anchor)


def after(path, anchor, extra):
    edit(path, anchor, anchor + extra)


# ---------------------------------------------------------------- platform definition
edit('lib/framework/wzglobal.h', '#elif defined(__linux__) || defined(__linux)\n#  define WZ_OS_LINUX\n',
     '#elif defined(__ANDROID__)\n#  define WZ_OS_ANDROID\n#elif defined(__linux__) || defined(__linux)\n#  define WZ_OS_LINUX\n')

# ---------------------------------------------------------------- build system
C = 'CMakeLists.txt'
edit(C, 'elseif("${CMAKE_CXX_COMPILER_ID}" MATCHES "GNU|Clang" AND NOT APPLE AND NOT CMAKE_SYSTEM_NAME MATCHES "Emscripten")',
     'elseif("${CMAKE_CXX_COMPILER_ID}" MATCHES "GNU|Clang" AND NOT APPLE AND NOT ANDROID AND NOT CMAKE_SYSTEM_NAME MATCHES "Emscripten")')
edit(C, 'add_subdirectory(data)\n', 'if(NOT ANDROID) # the APK carries the official release\'s data files, unmodified\n\tadd_subdirectory(data)\nendif()\n')
edit(C, 'add_subdirectory(doc)\nadd_subdirectory(po)\nadd_subdirectory(src)\nadd_subdirectory(pkg)\n',
     'if(NOT ANDROID)\n\tadd_subdirectory(doc)\n\tadd_subdirectory(po)\nendif()\nadd_subdirectory(src)\nif(NOT ANDROID)\n\tadd_subdirectory(pkg)\nendif()\n')

S = 'src/CMakeLists.txt'
edit(S, 'add_executable(warzone2100 ${HEADERS} ${SRC} "${wz2100_autorevision_h_file}" ${_additionalSourceFiles})\n',
     'if(ANDROID)\n'
     '\t# SDLActivity loads the game as a shared library and calls its SDL_main()\n'
     '\tadd_library(warzone2100 SHARED ${HEADERS} ${SRC} "${wz2100_autorevision_h_file}" ${_additionalSourceFiles})\n'
     '\ttarget_link_libraries(warzone2100 android log EGL GLESv3)\n'
     '\ttarget_link_options(warzone2100 PRIVATE "-Wl,--version-script=${PROJECT_SOURCE_DIR}/platforms/android/exports.map")\n'
     'else()\n'
     '\tadd_executable(warzone2100 ${HEADERS} ${SRC} "${wz2100_autorevision_h_file}" ${_additionalSourceFiles})\n'
     'endif()\n')
edit(S, 'SET_TARGET_PROPERTIES(warzone2100 PROPERTIES OUTPUT_NAME "warzone2100${WZ_OUTPUT_BINARY_SUFFIX}")\n',
     'SET_TARGET_PROPERTIES(warzone2100 PROPERTIES OUTPUT_NAME "warzone2100${WZ_OUTPUT_BINARY_SUFFIX}")\n'
     'if(ANDROID)\n\tSET_TARGET_PROPERTIES(warzone2100 PROPERTIES OUTPUT_NAME "main")\nendif()\n')
edit(S, '# Dependencies\nadd_dependencies(warzone2100 data)\n', '# Dependencies\nif(TARGET data)\n\tadd_dependencies(warzone2100 data)\nendif()\n')

edit(GNS + 'src/tier0/dbg.cpp', '#elif IsLinux()\n	static FILE *fp;\n', '#elif IsLinux() || IsAndroid()\n	static FILE *fp;\n')
# Android's headers make these constants unsigned long
for name in ('INADDR_LOOPBACK', 'INADDR_BROADCAST'):
    edit(GNS + 'src/tier1/netadr.cpp', f'BigDWord( {name} )', f'BigDWord( (uint32){name} )')
# The bundled JPEG library is configured separately and needs to be told the target as well
edit('lib/ivis_opengl/CMakeLists.txt', '''		set(_additional_ext_proj_cmake_args "-DCMAKE_TOOLCHAIN_FILE=${_absolute_cmake_toolchain_file}")
	endif()
''', '''		set(_additional_ext_proj_cmake_args "-DCMAKE_TOOLCHAIN_FILE=${_absolute_cmake_toolchain_file}")
	endif()
	if(ANDROID)
		list(APPEND _additional_ext_proj_cmake_args "-DANDROID_ABI=${ANDROID_ABI}" "-DANDROID_PLATFORM=${ANDROID_PLATFORM}"
			"-DCMAKE_BUILD_TYPE=${CMAKE_BUILD_TYPE}" -DCMAKE_POSITION_INDEPENDENT_CODE=ON)
	endif()
''')
for path in (GNS + 'CMakeLists.txt', GNS + 'src/CMakeLists.txt'):
    edit(path, '	if(CMAKE_SYSTEM_NAME MATCHES Linux)\n', '	if(CMAKE_SYSTEM_NAME MATCHES Linux OR ANDROID)\n')

# ---------------------------------------------------------------- protocol version
# Upstream counts the annotated git tags to number the protocol, which goes wrong in a clone that
# lacks some of the old ones. The official 4.7.0 executables contain 0x4000 / 104.
edit('lib/netplay/autorevision_netplay.cmake', '	set(NETCODE_VERSION_MINOR ${VCS_TAG_TAG_COUNT})\n', '	set(NETCODE_VERSION_MINOR 104)\n')

after('lib/netplay/netplay.h', 'uint32_t NETGetMinorVersion();\n', 'bool NETisConnectedToHost(); ///< true while this client has a connection to a host, from joining until leaving\n')
before('lib/netplay/netplay.cpp', 'uint32_t NETGetMajorVersion()\n', 'bool NETisConnectedToHost()\n{\n	return bsocket != nullptr;\n}\n\n')

# Android's getaddrinfo refuses this flag. It only matters for lookups limited to IPv6, which this is not.
edit('lib/netplay/tcp/netsocket.cpp', '#ifdef AI_V4MAPPED\n', '#if defined(AI_V4MAPPED) && !defined(WZ_OS_ANDROID)\n')

# ---------------------------------------------------------------- application interface
W = 'lib/framework/wzapp.h'
edit(W, 'WzString wzGetPlatform();\n', '''WzString wzGetPlatform();

// --- Speczone: touch input and background running (see src/touchcontrols.cpp, lib/sdl/android_support.cpp)
struct WzTouchPoint
{
	int64_t id;
	float x; ///< game screen coordinates, like mouseX()
	float y;
};
enum class WzTouchPhase { Down, Move, Up, Cancel };
typedef std::function<void (WzTouchPhase phase, const WzTouchPoint& point)> WzTouchHandler;
void wzSetTouchHandler(const WzTouchHandler& handler);
void wzInjectMouseMotion(float x, float y);
void wzInjectMouseButton(int mouseKeyCode, bool down); ///< at the current mouse position
void wzInjectScroll(int steps); ///< scroll wheel steps, for lists only: does not trigger wheel key bindings
bool wzIsInBackground(); ///< true while the app has no window to draw to
''')

M = 'lib/sdl/main_sdl.cpp'
after(M, '#include "cursors_sdl.h"\n', '#include "android_support.h"\n')
edit(M, '#if defined(__EMSCRIPTEN__)\n// EMSCRIPTEN:\n', '#if defined(__EMSCRIPTEN__) || defined(WZ_OS_ANDROID)\n// EMSCRIPTEN, ANDROID:\n')
edit(M, '''	return {WINDOW_MODE::windowed};
#else
	return {WINDOW_MODE::fullscreen, WINDOW_MODE::windowed};
#endif
''', '''	return {WINDOW_MODE::windowed};
#elif defined(WZ_OS_ANDROID)
	return {WINDOW_MODE::fullscreen};
#else
	return {WINDOW_MODE::fullscreen, WINDOW_MODE::windowed};
#endif
''')
edit(M, '''		fullscreen = WINDOW_MODE::windowed;
		war_setWindowMode(fullscreen); // persist the change
''', '''		fullscreen = supportedFullscreenModes.front();
		war_setWindowMode(fullscreen); // persist the change
''')
# Always "desktop full": there is no other display mode to pick
edit(M, '''#if defined(__EMSCRIPTEN__)
	// Always Desktop Full mode for Emscripten
	return wzChangeFullscreenDisplayMode(nullopt);
''', '''#if defined(__EMSCRIPTEN__) || defined(WZ_OS_ANDROID)
	// Always Desktop Full mode for Emscripten and Android
	return wzChangeFullscreenDisplayMode(nullopt);
''')
before(M, '''	WZwindow = SDL_CreateWindowWithProperties(props);
''', '''#if defined(WZ_OS_ANDROID)
	// Hide the system bars from the start, so that the surface has its final size
	SDL_SetBooleanProperty(props, SDL_PROP_WINDOW_CREATE_FULLSCREEN_BOOLEAN, true);
#endif

''')
before(M, '''	// Check that the actual window size matches the desired window size (but not for classic fullscreen mode)
''', '''#if defined(WZ_OS_ANDROID)
	// A phone packs a lot of pixels into a small screen: unless the user has chosen a display scale,
	// use the largest one that still leaves the interface the space it needs.
	{
		unsigned int bestDisplayScale = wzGetMaximumDisplayScaleForWindowSize(resultingWidth, resultingHeight);
		if (bestDisplayScale >= 100 && (bestDisplayScale < wzGetCurrentDisplayScale() || (war_getAutoAdjustDisplayScale() && war_GetDisplayScale() == 100)))
		{
			setDisplayScale(bestDisplayScale);
			wzGetMinimumWindowSizeForDisplayScaleFactor(&minWindowWidth, &minWindowHeight);
		}
		debug(LOG_INFO, "Screen: %d x %d, display scale %u%%", resultingWidth, resultingHeight, wzGetCurrentDisplayScale());
	}
#endif

''')
edit(M, '#if !defined(WZ_OS_MAC) && !defined(__EMSCRIPTEN__) // Do not use this method to set the window icon on macOS or Emscripten\n',
     '#if !defined(WZ_OS_MAC) && !defined(__EMSCRIPTEN__) && !defined(WZ_OS_ANDROID) // Do not use this method to set the window icon on macOS or Emscripten\n')
edit(M, '''	const Uint32 sdl_init_flags = SDL_INIT_EVENTS;
''', '''#if defined(WZ_OS_ANDROID)
	static bool androidPreInitDone = false;
	if (!androidPreInitDone)
	{
		androidPreInitDone = true;
		wzAndroidPreInit();
	}
#endif
	const Uint32 sdl_init_flags = SDL_INIT_EVENTS;
''')
edit(M, '''static void inputHandleKeyEvent(SDL_KeyboardEvent *keyEvent)
{
''', '''static void inputHandleKeyEvent(SDL_KeyboardEvent *keyEvent)
{
	if (keyEvent->scancode == SDL_SCANCODE_AC_BACK)
	{
		// Android's Back does what Escape does
		keyEvent->scancode = SDL_SCANCODE_ESCAPE;
		keyEvent->key = SDLK_ESCAPE;
	}
''')
before(M, '''static int copied_argc = 0;
static char** copied_argv = nullptr;
''', '''// MARK: - Touch input

static WzTouchHandler touchHandler;

void wzSetTouchHandler(const WzTouchHandler& handler)
{
	touchHandler = handler;
}

void wzInjectMouseMotion(float x, float y)
{
	SDL_MouseMotionEvent motionEvent = {};
	motionEvent.type = SDL_EVENT_MOUSE_MOTION;
	motionEvent.x = std::max(x, 0.f) * current_displayScaleFactor;
	motionEvent.y = std::max(y, 0.f) * current_displayScaleFactor;
	inputHandleMouseMotionEvent(&motionEvent);
}

void wzInjectMouseButton(int mouseKeyCode, bool down)
{
	SDL_MouseButtonEvent buttonEvent = {};
	buttonEvent.type = (down) ? SDL_EVENT_MOUSE_BUTTON_DOWN : SDL_EVENT_MOUSE_BUTTON_UP;
	switch (mouseKeyCode)
	{
	case MOUSE_LMB: buttonEvent.button = SDL_BUTTON_LEFT; break;
	case MOUSE_MMB: buttonEvent.button = SDL_BUTTON_MIDDLE; break;
	case MOUSE_RMB: buttonEvent.button = SDL_BUTTON_RIGHT; break;
	default: return;
	}
	buttonEvent.x = (static_cast<float>(mouseXPos) + 0.5f) * current_displayScaleFactor;
	buttonEvent.y = (static_cast<float>(mouseYPos) + 0.5f) * current_displayScaleFactor;
	inputHandleMouseButtonEvent(&buttonEvent);
}

void wzInjectScroll(int steps)
{
	mouseWheelSpeed += Vector2i(0, steps);
}

static void inputHandleFingerEvent(const SDL_TouchFingerEvent *fingerEvent)
{
	if (!touchHandler)
	{
		return;
	}
	WzTouchPoint point;
	point.id = static_cast<int64_t>(fingerEvent->fingerID);
	point.x = fingerEvent->x * static_cast<float>(windowWidth) / current_displayScaleFactor;
	point.y = fingerEvent->y * static_cast<float>(windowHeight) / current_displayScaleFactor;
	switch (fingerEvent->type)
	{
	case SDL_EVENT_FINGER_DOWN: touchHandler(WzTouchPhase::Down, point); break;
	case SDL_EVENT_FINGER_MOTION: touchHandler(WzTouchPhase::Move, point); break;
	case SDL_EVENT_FINGER_UP: touchHandler(WzTouchPhase::Up, point); break;
	case SDL_EVENT_FINGER_CANCELED: touchHandler(WzTouchPhase::Cancel, point); break;
	default: break;
	}
}

#if !defined(WZ_OS_ANDROID)
bool wzIsInBackground()
{
	return false;
}
#endif

''')
after(M, '''			inputHandleMouseWheelEvent(&event.wheel);
			break;
''', '''		case SDL_EVENT_FINGER_DOWN:
		case SDL_EVENT_FINGER_MOTION:
		case SDL_EVENT_FINGER_UP:
		case SDL_EVENT_FINGER_CANCELED:
			inputHandleFingerEvent(&event.tfinger);
			break;
''')
edit(M, '''	processScreenSizeChangeNotificationIfNeeded();
	mainLoop();				// WZ does its thing
''', '''#if defined(WZ_OS_ANDROID)
	wzAndroidFrame();
#endif
	processScreenSizeChangeNotificationIfNeeded();
	mainLoop();				// WZ does its thing
''')
edit(M, '''void wzPumpEventsWhileLoading()
{
	SDL_PumpEvents();
}
''', '''void wzPumpEventsWhileLoading()
{
#if defined(WZ_OS_ANDROID)
	// SDL waits 100 ms for every pump while the app is in the background: don't let that slow down
	// loading, or the match would start without us.
	static uint32_t lastPump = 0;
	if (wzIsInBackground() && wzGetTicks() - lastPump < 1000)
	{
		return;
	}
	SDL_PumpEvents();
	lastPump = wzGetTicks();
	wzAndroidFrame();
#else
	SDL_PumpEvents();
#endif
}
''')

# ---------------------------------------------------------------- graphics
G = 'lib/ivis_opengl/gfx_api_gl.cpp'
edit(G, 'bool gl_context::shouldDraw()\n{\n\treturn viewportWidth > 0 && viewportHeight > 0;\n}',
     'bool gl_context::shouldDraw()\n{\n\treturn viewportWidth > 0 && viewportHeight > 0 && !wzIsInBackground();\n}')
# The 3D view has its own framebuffer. Phone screens have far more pixels than their GPUs can shade with
# this engine, so draw it with at most 720 lines and scale it up. Text and menus stay at full resolution.
before(G, 'bool gl_context::createSceneRenderpass()\n', '''static uint32_t sceneSize(uint32_t viewportSize, uint32_t viewportHeight)
{
#if defined(WZ_OS_ANDROID)
	constexpr uint32_t MAX_SCENE_LINES = 720;
	if (viewportHeight > MAX_SCENE_LINES)
	{
		viewportSize = static_cast<uint32_t>(static_cast<uint64_t>(viewportSize) * MAX_SCENE_LINES / viewportHeight);
	}
#endif
	return std::max<uint32_t>(viewportSize, 2);
}

''')
after(G, '#include "gfx_api_gl.h"\n', 'static uint32_t sceneSize(uint32_t viewportSize, uint32_t viewportHeight);\n')
edit(G, '''	sceneFramebufferWidth = std::max<uint32_t>(viewportWidth, 2);
	sceneFramebufferHeight = std::max<uint32_t>(viewportHeight, 2);
''', '''	sceneFramebufferWidth = sceneSize(viewportWidth, viewportHeight);
	sceneFramebufferHeight = sceneSize(viewportHeight, viewportHeight);
''')
edit(G, '''		uint32_t newSceneFramebufferWidth = std::max<uint32_t>(viewportWidth, 2);
		uint32_t newSceneFramebufferHeight = std::max<uint32_t>(viewportHeight, 2);
''', '''		uint32_t newSceneFramebufferWidth = sceneSize(viewportWidth, viewportHeight);
		uint32_t newSceneFramebufferHeight = sceneSize(viewportHeight, viewportHeight);
''')
# Some mobile GLSL compilers tokenize inactive #error lines and reject the quotes around
# the message ("L0001: Unknown character"). Keep the directive, drop the message text.
before(G, '// Read shader into text buffer\n', r'''// Replace #error message text so mobile shader compilers accept inactive directives.
static void stripShaderErrorMessageText(std::string& shaderStr)
{
	static const std::regex re("[ \t]*#[ \t]*error[^\r\n]*");
	shaderStr = std::regex_replace(shaderStr, re, "#error unsupported_shader_version");
}

''')
edit(G, '''	ancestorIncludesPlusMe.push_back(name);
	patchShaderHandleIncludes(strResult, ancestorIncludesPlusMe);

	return strResult;
''', '''	ancestorIncludesPlusMe.push_back(name);
	patchShaderHandleIncludes(strResult, ancestorIncludesPlusMe);
	stripShaderErrorMessageText(strResult);

	return strResult;
''')
# A failed shader build leaves the pipeline helper with a null pso; bind() must not dereference it
edit(G, '''	gl_pipeline_id* newPSOId = static_cast<gl_pipeline_id*>(pso);
	// lookup pipeline
''', '''	gl_pipeline_id* newPSOId = static_cast<gl_pipeline_id*>(pso);
	if (newPSOId == nullptr)
	{
		return;
	}
	// lookup pipeline
''')
# Phone drivers report hundreds of performance hints per second, on the thread that is drawing
edit(G, '''	if (khr_debug)
	{
		enableDebugMessageCallbacks();
	}
''', '''#if !defined(WZ_OS_ANDROID)
	if (khr_debug)
	{
		enableDebugMessageCallbacks();
	}
#endif
''')
edit('src/warzoneconfig.cpp', '''	uint32_t shadowFilterSize = 5;
	uint32_t shadowMapResolution = 0;''', '''#if defined(WZ_OS_ANDROID)
	uint32_t shadowFilterSize = 3;
	uint32_t shadowMapResolution = 1024;
#else
	uint32_t shadowFilterSize = 5;
	uint32_t shadowMapResolution = 0;''')
edit('src/warzoneconfig.cpp', '''	bool pointLightLighting = false;
''', '''#endif
	bool pointLightLighting = false;
''')
after('lib/sdl/gfx_api_gl_sdl.cpp', '#include "gfx_api_gl_sdl.h"\n', '#include "lib/framework/wzapp.h"\n')
edit('lib/sdl/gfx_api_gl_sdl.cpp', '	SDL_GL_SwapWindow(window);\n', '	if (wzIsInBackground())\n	{\n		return; // there is no surface to show the frame on\n	}\n	SDL_GL_SwapWindow(window);\n')
edit('src/terrain.cpp', '''	// If <= 8 GiB system RAM, default to medium ("normal")
''', '''#if defined(WZ_OS_ANDROID)
	// The APK leaves out the 96 MB of high quality terrain textures
	return TerrainShaderQuality::MEDIUM;
#endif

	// If <= 8 GiB system RAM, default to medium ("normal")
''')

# ---------------------------------------------------------------- sound
after('lib/sound/audio.h', 'void audio_StopAll();\n', 'void sound_SetSilenced(bool silenced); ///< mutes everything, including music, without losing its place\n')
before('lib/sound/openal_track.cpp', 'ALCint HRTFModeToALCint(HRTFMode mode)\n', '''void sound_SetSilenced(bool silenced)
{
	if (openal_initialized)
	{
		alListenerf(AL_GAIN, (silenced) ? 0.f : 1.f);
	}
}

''')

# ---------------------------------------------------------------- crash handler: Android writes its own reports
E = 'lib/exceptionhandler/exceptionhandler.cpp'
edit(E, '#elif defined(WZ_OS_UNIX) && !defined(WZ_OS_MAC) && !defined(__EMSCRIPTEN__)\n	programCommand = argv[0];\n',
     '#elif defined(WZ_OS_UNIX) && !defined(WZ_OS_MAC) && !defined(__EMSCRIPTEN__) && !defined(WZ_OS_ANDROID)\n	programCommand = argv[0];\n')

# ---------------------------------------------------------------- startup
P = 'src/main.cpp'
after(P, '#include "wzapi.h"\n', '#include "touchcontrols.h"\n#include "lib/sdl/android_support.h"\n')
edit(P, '	int result = PHYSFS_init(argv_0);\n', '''#if defined(WZ_OS_ANDROID)
	// On Android PhysicsFS wants the Java environment and activity in place of the program's path
	PHYSFS_AndroidInit androidInit;
	androidInit.jnienv = wzAndroidGetJNIEnv();
	androidInit.context = wzAndroidGetActivity();
	argv_0 = reinterpret_cast<const char *>(&androidInit);
#endif
	int result = PHYSFS_init(argv_0);
''')
edit(P, '''	// Check PREFIX-based paths
	std::string tmpstr;

	// Find out which PREFIX we are in...
	std::string prefix = getWZInstallPrefix();
	std::string dirSeparator(PHYSFS_getDirSeparator());
''', '''	// Check PREFIX-based paths
	std::string tmpstr;

	// Find out which PREFIX we are in...
#if defined(WZ_OS_ANDROID)
	std::string prefix = wzAndroidGetInternalStoragePath(); // the app unpacks the game data to <files>/data/
#else
	std::string prefix = getWZInstallPrefix();
#endif
	std::string dirSeparator(PHYSFS_getDirSeparator());
''')
edit(P, '	debug_register_callback(debug_callback_stderr, nullptr, nullptr, nullptr);\n', '''	debug_register_callback(debug_callback_stderr, nullptr, nullptr, nullptr);
#if defined(WZ_OS_ANDROID)
	debug_register_callback(wzAndroidLogCallback, nullptr, nullptr, nullptr);
#endif
''')
edit(P, '	wzMainEventLoop(mainShutdown);\n', '	touchControlsInitialise();\n\n	wzMainEventLoop(mainShutdown);\n')
edit(P, '''	frameUpdate(); // General housekeeping

	pie_ScreenFrameRenderBegin();
''', '''	frameUpdate(); // General housekeeping
	touchControlsFrame();

	static bool wasInBackground = false;
	if (wasInBackground != wzIsInBackground())
	{
		wasInBackground = !wasInBackground;
		sound_SetSilenced(wasInBackground);
		if (wasInBackground)
		{
			saveConfig(); // Android may close the app from here without letting it shut down
		}
	}
#if defined(WZ_OS_ANDROID)
	// Keep the phone from suspending the app while it is connected to a game, even with the screen off
	wzAndroidSetConnectedToGame(NETisConnectedToHost());
#endif

	pie_ScreenFrameRenderBegin();
''')

# ---------------------------------------------------------------- https certificates
U = 'src/urlrequest_curl.cpp'
edit(U, '		curl_easy_setopt(handle, CURLOPT_URL, url().c_str());\n', '''		curl_easy_setopt(handle, CURLOPT_URL, url().c_str());
#if defined(WZ_OS_ANDROID)
		// Written at each start by the app, from the phone's own list of trusted authorities
		curl_easy_setopt(handle, CURLOPT_CAINFO, (wzAndroidGetInternalStoragePath() + "/cacert.pem").c_str());
#endif
''')
after(U, '#include "urlrequest_private.h"\n', '#include "lib/sdl/android_support.h"\n')

# ---------------------------------------------------------------- spectator-first interface
edit('src/display.cpp', '''static inline bool shouldProcessEdgeScroll()
{
''', '''static inline bool shouldProcessEdgeScroll()
{
#if defined(WZ_OS_ANDROID)
	return false; // fingers move the camera directly
#endif
''')

F = 'src/frontend.cpp'
edit(F, '''void startTitleMenu()
{
	intRemoveReticule();

	addBackdrop();
	addTopForm(false);
	addBottomForm();

''', '''void startTitleMenu()
{
	intRemoveReticule();

	addBackdrop();
	addTopForm(false);
	addBottomForm();

#if defined(WZ_OS_ANDROID)
	addTextButton(FRONTEND_JOIN, FRONTEND_POS2X, FRONTEND_POS3Y, _("Watch Live Games"), WBUT_TXTCENTRE);
	addTextButton(FRONTEND_REPLAY, FRONTEND_POS3X, FRONTEND_POS4Y, _("Watch a Replay"), WBUT_TXTCENTRE);
	addTextButton(FRONTEND_OPTIONS, FRONTEND_POS5X, FRONTEND_POS5Y, _("Options"), WBUT_TXTCENTRE);
	addTextButton(FRONTEND_QUIT, FRONTEND_POS8X, FRONTEND_POS8Y, _("Quit"), WBUT_TXTCENTRE);
	addSideText(FRONTEND_SIDETEXT, FRONTEND_SIDEX, FRONTEND_SIDEY, "SPECZONE 2100");
	addSmallTextButton(FRONTEND_HYPERLINK, FRONTEND_POS9X, FRONTEND_POS9Y, _("Official site: http://wz2100.net/"), 0);
	return;
#endif

''')
edit(F, '''bool runTitleMenu()
{
''', '''static void loadOK();

bool runTitleMenu()
{
#if defined(WZ_OS_ANDROID)
	if (bLoadSaveUp)
	{
		if (runLoadSave(false)) // a replay was chosen
		{
			loadOK();
		}
		if (bLoadSaveUp)
		{
			displayLoadSave();
		}
		return true;
	}
#endif
''')
edit(F, '''	case FRONTEND_QUIT:
		changeTitleMode(QUIT);
		break;
	case FRONTEND_MULTIPLAYER:
''', '''	case FRONTEND_QUIT:
		changeTitleMode(QUIT);
		break;
#if defined(WZ_OS_ANDROID)
	case FRONTEND_JOIN:
		changeTitleUI(std::make_shared<WzGameBrowserTitleUI>(wzTitleUICurrent));
		break;
	case FRONTEND_REPLAY:
		SPinit(LEVEL_TYPE::SKIRMISH);
		bMultiPlayer = true;
		game.maxPlayers = DEFAULTSKIRMISHMAPMAXPLAYERS;
		addLoadSave(LOADREPLAY_FRONTEND_MULTI, _("Load Multiplayer Replay"));
		break;
#endif
	case FRONTEND_MULTIPLAYER:
''')

R = 'src/wrappers.cpp'
after(R, '#include "titleui/titleui.h"\n', '#include "titleui/gamebrowser.h"\n')
edit(R, '''			changeTitleMode(TITLE);			// normal game, run main title screen.
''', '''			changeTitleMode(TITLE);			// normal game, run main title screen.
#if defined(WZ_OS_ANDROID)
			// Go straight to the list of live games
			changeTitleUI(std::make_shared<WzGameBrowserTitleUI>(wzTitleUICurrent));
#endif
''')

# This code runs again after every match. A link opens the app on one game; leaving it must not join it again.
edit(R, '''	if (firstcall)
	{
		firstcall = false;
''', '''	if (firstcall)
	{
		firstcall = false;
#if defined(WZ_OS_ANDROID)
		static bool returningFromMatch = false;
		const bool followLink = !returningFromMatch;
		returningFromMatch = true;
		if (!followLink)
		{
			iptoconnect[0] = '\\0';
		}
#else
		const bool followLink = true;
#endif
''')
edit(R, 'else if (!cli_lobby_game_to_connect_str().empty())', 'else if (followLink && !cli_lobby_game_to_connect_str().empty())')

# Lines of the in-game menu tall enough for a finger
edit('src/ingameop.h', '#define INTINGAMEOPLINE_H\t\t17\n', '''#if defined(WZ_OS_ANDROID)
#define INTINGAMEOPLINE_H\t\t30
#else
#define INTINGAMEOPLINE_H\t\t17
#endif
''')
edit('src/ingameop.h', '#define\tINTINGAMEOP_OP_H\t\t15\n', '''#if defined(WZ_OS_ANDROID)
#define\tINTINGAMEOP_OP_H\t\t28
#else
#define\tINTINGAMEOP_OP_H\t\t15
#endif
''')

B = 'src/titleui/widgets/gamebrowserform.cpp'
edit(B, '''		row->addOnClickHandler([weakSelf, idx](W_BUTTON&) {
			auto strongSelf = weakSelf.lock();
			ASSERT_OR_RETURN(, strongSelf != nullptr, "Parent no longer exists?");
			strongSelf->joinLobbyGame(idx, false);
		});
''', '''#if defined(WZ_OS_ANDROID)
		const bool joinAsSpectator = true;
		if (isEnabledListing && gameInfo.spectators.availableSlots() <= 0)
		{
			row->setDisabled(true);
			row->setDisabledColor(pal_RGBA(0,0,0,120));
			row->setTip(_("This game has no free spectator slots."));
		}
		else if (isEnabledListing && gameInfo.players.current >= gameInfo.players.max)
		{
			// See NETallowJoining: 4.7.0 hosts apply the player limit to spectators as well
			row->setTip(_("Every player seat is taken. Hosts let spectators in only while at least one is free."));
		}
#else
		const bool joinAsSpectator = false;
#endif
		row->addOnClickHandler([weakSelf, idx, joinAsSpectator](W_BUTTON&) {
			auto strongSelf = weakSelf.lock();
			ASSERT_OR_RETURN(, strongSelf != nullptr, "Parent no longer exists?");
			strongSelf->joinLobbyGame(idx, joinAsSpectator);
		});
''')
# Connecting to an address offers only what this app is for
edit(B, '''		addClickableJoinMenuItem(popoverMenu, _("Join as Player"), [weakSelf](WIDGET_KEY) {
			auto strongSelf = weakSelf.lock();
			ASSERT_OR_RETURN(, strongSelf != nullptr, "Null widget?");
			strongSelf->submitInputBox(false);
		})->setDisabled(inputItemsDisabled);
''', '''#if !defined(WZ_OS_ANDROID)
		addClickableJoinMenuItem(popoverMenu, _("Join as Player"), [weakSelf](WIDGET_KEY) {
			auto strongSelf = weakSelf.lock();
			ASSERT_OR_RETURN(, strongSelf != nullptr, "Null widget?");
			strongSelf->submitInputBox(false);
		})->setDisabled(inputItemsDisabled);
#endif
''')
edit(B, '''		addClickableJoinMenuItem(popoverMenu, _("Join as Player"), [weakSelf, lastIPServerName](WIDGET_KEY) {
			auto strongSelf = weakSelf.lock();
			ASSERT_OR_RETURN(, strongSelf != nullptr, "Null widget?");
			strongSelf->submit(WzString::fromUtf8(lastIPServerName), false);
		});
''', '''#if !defined(WZ_OS_ANDROID)
		addClickableJoinMenuItem(popoverMenu, _("Join as Player"), [weakSelf, lastIPServerName](WIDGET_KEY) {
			auto strongSelf = weakSelf.lock();
			ASSERT_OR_RETURN(, strongSelf != nullptr, "Null widget?");
			strongSelf->submit(WzString::fromUtf8(lastIPServerName), false);
		});
#endif
''')

edit('src/screens/joiningscreen.cpp', '''		txt = _("Game is full");
''', '''#if defined(WZ_OS_ANDROID)
		txt = _("Every player seat is taken. Hosts let spectators in only while at least one is free.");
#else
		txt = _("Game is full");
#endif
''')

# The automatic display scale treats 100% as "not chosen yet", so remember when it was chosen
edit('src/titleui/options/interfaceoptions.cpp', '''				war_SetDisplayScale(newValue);
''', '''				war_SetDisplayScale(newValue);
#if defined(WZ_OS_ANDROID)
				war_setAutoAdjustDisplayScale(false);
#endif
''')
# The first start picks the largest scale that fits, so a smaller one is the user's choice: don't question it
edit(F, '''		if ((suggestedDisplayScale > currentDisplayScale)
''', '''#if defined(WZ_OS_ANDROID)
		suggestedDisplayScale = currentDisplayScale;
#endif
		if ((suggestedDisplayScale > currentDisplayScale)
''')

L = 'src/multiint.cpp'
# This app only watches: never offer to play, and answer "no" when a host asks
edit(L, '''	bool displayMoveToPlayersButton = canChangeSpectatorStatus && isSpectator;
''', '''	bool displayMoveToPlayersButton = canChangeSpectatorStatus && isSpectator;
#if defined(WZ_OS_ANDROID)
	displayMoveToPlayersButton = displayMoveToPlayersButton && NetPlay.isHost;
#endif
''')
before(L, '''		if (!hasNotificationsWithTag(SLOTTYPE_REQUEST_TAG))
''', '''#if defined(WZ_OS_ANDROID)
		if (!desiredIsSpectator)
		{
			// Asking for the slot type we already have is how a client declines
			SendPlayerSlotTypeRequest(selectedPlayer, true);
			return true;
		}
#endif

''')
# Focusing the edit box brings up the on-screen keyboard, over the chat
edit(L, '''	// Auto-click edit box
	W_CONTEXT sContext = W_CONTEXT::ZeroContext();
	editBox->clicked(&sContext);
''', '''	if (wzSeemsLikeNonTouchPlatform())
	{
		// Auto-click edit box
		W_CONTEXT sContext = W_CONTEXT::ZeroContext();
		editBox->clicked(&sContext);
	}
''')

# The button that opens the player stats is 37 x 17: draw it at twice the size, and let the whole corner around it count
T = 'src/spectatorwidgets.cpp'
before(T, 'bool specLayerInit(bool showButton /*= true*/)\n', '''#if defined(WZ_OS_ANDROID)
constexpr int SPEC_STATS_ICON_X = 12; // within the button
constexpr int SPEC_STATS_ICON_Y = 6;
constexpr int SPEC_STATS_ICON_SCALE = 2;

static void displayLargeSpecStatsButton(WIDGET *psWidget, UDWORD xOffset, UDWORD yOffset)
{
	if (bDisplayMultiJoiningStatus)
	{
		return;
	}
	const int x0 = xOffset + psWidget->x();
	const int y0 = yOffset + psWidget->y();
	const bool highlight = (psWidget->getState() & WBUT_HIGHLIGHT) != 0;
	// Blue hexagon background; the stats icon's own background matches this blue
	iV_DrawImageTint(IntImages, IMAGE_RETICULE_GREY, x0, y0, pal_RGBA(130, 141, 241, 255), Vector2f(psWidget->width(), psWidget->height()));
	// 1.5x, not 2x: the icon must sit inside the hexagon
	const Vector2f size(iV_GetImageWidth(IntImages, IMAGE_SPECSTATS_UP) * SPEC_STATS_ICON_SCALE * 3 / 4, iV_GetImageHeight(IntImages, IMAGE_SPECSTATS_UP) * SPEC_STATS_ICON_SCALE * 3 / 4);
	iV_DrawImageTint(IntImages, (highlight) ? IMAGE_SPECSTATS_DOWN : IMAGE_SPECSTATS_UP,
		x0 + (psWidget->width() - static_cast<int>(size.x)) / 2, y0 + (psWidget->height() - static_cast<int>(size.y)) / 2, WZCOL_WHITE, size);
}
#endif

''')
edit(T, '''			specStatsButton->setGeometry(x, y, width, height);
''', '''#if defined(WZ_OS_ANDROID)
			specStatsButton->displayFunction = displayLargeSpecStatsButton;
			x = 2; // not 0: touchcontrols.cpp parks the mouse at 0, 0, where it must not bring up the tooltip
			y = 2;
			width = width * SPEC_STATS_ICON_SCALE + 2 * SPEC_STATS_ICON_X;
			height = height * SPEC_STATS_ICON_SCALE + 2 * SPEC_STATS_ICON_Y;
#endif
			specStatsButton->setGeometry(x, y, width, height);
''')
# Messages start below that button
edit('src/console.cpp', '''		setConsoleSizePos(16, (!challengeActive && (game.type == LEVEL_TYPE::SKIRMISH)) ? 32 : (32 + TIMER_Y), pie_GetVideoBufferWidth() - 32);
''', '''#if defined(WZ_OS_ANDROID)
		constexpr int consoleY = 48;
#else
		constexpr int consoleY = 32;
#endif
		setConsoleSizePos(16, (!challengeActive && (game.type == LEVEL_TYPE::SKIRMISH)) ? consoleY : (consoleY + TIMER_Y), pie_GetVideoBufferWidth() - 32);
''')

# A tap is a left click. In this mode it selects, and on the minimap it moves the view; in the other it gives orders.
edit('src/configuration.cpp', '''	setRightClickOrders(iniGetBool("RightClickOrders", false).value());
''', '''#if defined(WZ_OS_ANDROID)
	setRightClickOrders(true);
#else
	setRightClickOrders(iniGetBool("RightClickOrders", false).value());
#endif
''')

edit('src/configuration.cpp', 'iniGetString("playerName", _("Player"))', '''iniGetString("playerName",
#if defined(WZ_OS_ANDROID)
		"Speczone"
#else
		_("Player")
#endif
		)''')

written = [path for path, text in pending.items() if write_if_changed(os.path.join(tree, path), text.encode('utf-8'))]
for root, _, files in os.walk(overlay):
    for name in files:
        source = os.path.join(root, name)
        path = os.path.relpath(source, overlay)
        with open(source, 'rb') as f:
            if write_if_changed(os.path.join(tree, path), f.read()):
                written.append(path)
# Undo edits from an earlier version of this script that are gone from this one
changed = subprocess.run(['git', '-C', tree, 'diff', '--name-only'], check=True, stdout=subprocess.PIPE).stdout.decode().split()
for path in set(changed) - set(pending):
    subprocess.run(['git', '-C', tree, 'checkout', '-q', '--', path], check=True)
    written.append(path)
print(f'{len(pending)} files patched, {len(written)} changed on disk: {" ".join(sorted(written))}')
# ---------------------------------------------------------------- Android compact lobby UI
# Multiint.h constants: compact rows (13px = 38/3 rounded up), fixed 155px panels on Android.
# Desktop values stay unchanged under #else.

edit('src/multiint.h', '#define MULTIOP_PLAYERSH\t\t(384 + MULTIOP_PLAYERS_TABS_H + 1)\n', '#if defined(WZ_OS_ANDROID)\n#define MULTIOP_PLAYERSH\t\t(MULTIOP_PLAYERS_TABS_H + 1 + 10 * 13)\n#else\n#define MULTIOP_PLAYERSH\t\t(384 + MULTIOP_PLAYERS_TABS_H + 1)\n#endif\n')
edit('src/multiint.h', '#define\tMULTIOP_TEAMSHEIGHT\t\t38\n', '#if defined(WZ_OS_ANDROID)\n#define\tMULTIOP_TEAMSHEIGHT\t\t13\n#else\n#define\tMULTIOP_TEAMSHEIGHT\t\t38\n#endif\n')
edit('src/multiint.h', '#define MULTIOP_READY_HEIGHT\t\t38\n', '#if defined(WZ_OS_ANDROID)\n#define MULTIOP_READY_HEIGHT\t\t13\n#else\n#define MULTIOP_READY_HEIGHT\t\t38\n#endif\n')
edit('src/multiint.h', '#define\tMULTIOP_PLAYERHEIGHT\t38\n', '#if defined(WZ_OS_ANDROID)\n#define\tMULTIOP_PLAYERHEIGHT\t13\n#else\n#define\tMULTIOP_PLAYERHEIGHT\t38\n#endif\n')

# ---------------------------------------------------------------- Lobby player row: colour and name only on Android
# Code is added around the desktop statements, which stay as they are.
ANDROID = '#if defined(WZ_OS_ANDROID)\n'
DESKTOP = '#if !defined(WZ_OS_ANDROID)\n'
L = 'src/titleui/widgets/lobbyplayerrow.cpp'


def desktop_only(path, start, end):
    """Keeps everything from `start` up to, not including, `end` out of the Android build."""
    before(path, start, DESKTOP)
    before(path, end, '#endif\n')


desktop_only(L, '\t// add team button (also displays the spectator "eye" for spectators)\n', '\t// add player colour\n')
edit(L, '\twidget->colorButton->setGeometry(MULTIOP_TEAMSWIDTH, 0, MULTIOP_COLOUR_WIDTH, MULTIOP_PLAYERHEIGHT);\n',
     ANDROID + '\twidget->colorButton->setGeometry(0, 0, MULTIOP_COLOUR_WIDTH, MULTIOP_PLAYERHEIGHT);\n#else\n'
     '\twidget->colorButton->setGeometry(MULTIOP_TEAMSWIDTH, 0, MULTIOP_COLOUR_WIDTH, MULTIOP_PLAYERHEIGHT);\n#endif\n')
edit(L, '\t\tint x0 = MULTIOP_TEAMSWIDTH + MULTIOP_COLOUR_WIDTH;\n\t\tint width = psParent->readyButtonContainer->x() - x0;\n',
     ANDROID + '\t\tint x0 = MULTIOP_COLOUR_WIDTH;\n\t\tint width = psParent->width() - x0;\n#else\n'
     '\t\tint x0 = MULTIOP_TEAMSWIDTH + MULTIOP_COLOUR_WIDTH;\n\t\tint width = psParent->readyButtonContainer->x() - x0;\n#endif\n')
desktop_only(L, '\t// update team button tooltip\n', '\t// hide team button if needed\n')
desktop_only(L, '\tif (!alliancesSetTeamsBeforeGame(game.alliance) && !NetPlay.players[playerIdx].isSpectator && !trueMultiplayerMode)\n', '\t// update color tooltip')
after(L, 'void WzPlayerRow::updateReadyButton()\n{\n', ANDROID + '\treturn; // no ready or difficulty button on compact rows\n#endif\n')

after(L, '\tunsigned downloadProgress = NETgetDownloadProgress(j);\n\n\tdrawBoxForPlayerInfoSegment(j, x, y, psWidget->width(), psWidget->height());\n', r"""#if defined(WZ_OS_ANDROID)
	// Compact row: one line with the name, or the state of an empty slot
	const int textX = 4;
	std::string text;
	PIELIGHT textColour = WZCOL_FORM_TEXT;
	if (downloadProgress != 100)
	{
		char progressString[MAX_STR_LENGTH];
		ssprintf(progressString, j != selectedPlayer ? _("Sending Map: %u%% ") : _("Map: %u%% downloaded"), downloadProgress);
		text = progressString;
	}
	else if (ingame.localOptionsReceived && NetPlay.players[j].allocated)
	{
		text = getPlayerName(j);
		if (game.blindMode != BLIND_MODE::NONE && j == selectedPlayer && j > MAX_PLAYER_SLOTS)
		{
			text = NetPlay.players[j].name;
		}
		textColour = (j == selectedPlayer) ? WZCOL_TEXT_BRIGHT
			: (ingame.PingTimes[j] >= PING_LIMIT) ? WZCOL_FORM_PLAYER_NOPING : WZCOL_FORM_PLAYER_UNKNOWN;
	}
	else if (NetPlay.players[j].ai == AI_OPEN)
	{
		text = NetPlay.players[j].isSpectator ? _("Spectator") : _("Open");
	}
	else if (NetPlay.players[j].ai == AI_CLOSED)
	{
		text = _("Closed");
	}
	else
	{
		text = getPlayerName(j);
	}
	if (cache.fullMainText != text)
	{
		std::string shown = text;
		const int maxWidth = psWidget->width() - textX;
		if ((int)iV_GetTextWidth(shown.c_str(), font_small) > maxWidth)
		{
			while (!shown.empty() && (int)iV_GetTextWidth((shown + "...").c_str(), font_small) > maxWidth)
			{
				shown.resize(shown.size() - 1);
			}
			shown += "...";
		}
		cache.wzMainText.setText(WzString::fromUtf8(shown), font_small);
		cache.fullMainText = text;
	}
	cache.wzMainText.render(x + textX, y + (psWidget->height() - cache.wzMainText.lineSize()) / 2 - cache.wzMainText.aboveBase(), textColour);
	return;
#endif
""")

edit(L, '\t\tiV_DrawImageTc(FrontImages, IMAGE_PLAYERN, IMAGE_PLAYERN_TC, x + 3, y + 9, pal_GetTeamColour(player));\n\t\tFactionID faction = NetPlay.players[j].faction;\n\t\tiV_DrawImageFileAnisotropic(FrontImages, factionIcon(faction), x, y, Vector2f(11, 9));\n',
     ANDROID + '\t\tiV_DrawImageFileAnisotropicTint(FrontImages, IMAGE_PLAYERN, x + 3, y, Vector2f(13, 13), pal_GetTeamColour(player));\n#else\n'
     '\t\tiV_DrawImageTc(FrontImages, IMAGE_PLAYERN, IMAGE_PLAYERN_TC, x + 3, y + 9, pal_GetTeamColour(player));\n\t\tFactionID faction = NetPlay.players[j].faction;\n\t\tiV_DrawImageFileAnisotropic(FrontImages, factionIcon(faction), x, y, Vector2f(11, 9));\n#endif\n')

# ---------------------------------------------------------------- lobby options: only room name and map on Android
O = 'src/titleui/widgets/multilobbyoptions.cpp'
desktop_only(O, '\t// SECTION: "Match Options"\n', '\t// Refresh values for match options\n')
desktop_only(O, '\t// SECTION: "Limits"\n', '\tattach(optionsList);\n}\n\nvoid WzMultiLobbyOptionsImpl::setGameOptionStates()')
desktop_only(O, '\tauto setButtonState = [](', '}\n\nbool WzMultiLobbyOptionsImpl::getShowTotalOptionVotes')
desktop_only(O, '\t// update limit icons\n', '\toptionsList->setLayoutDirty();\n}')

# ---------------------------------------------------------------- bottom-centre hexagon row on Android
# One row of four same-sized hexagonal buttons at the bottom centre: player stats, align to
# north, in-game options and the intelligence display (F5). Everything else that used to sit
# around the bottom-left reticule stays off the phone screen.
edit('src/hci.h', '#define RET_FORMHEIGHT\t\t132\n', '''#define RET_FORMHEIGHT\t\t132
#if defined(WZ_OS_ANDROID)
// Bottom-centre row of hexagonal buttons: stats, north, options, intel
#define ANDROID_HEX_W 76
#define ANDROID_HEX_H 60
#define ANDROID_HEX_GAP 8
#define ANDROID_HEX_ROW_X0(screenW) (static_cast<int>(screenW) / 2 - (4 * ANDROID_HEX_W + 3 * ANDROID_HEX_GAP) / 2)
#define ANDROID_HEX_ROW_Y0(screenH) (static_cast<int>(screenH) - ANDROID_HEX_H - 2)
#endif
''')
H = 'src/hci.cpp'
# The intel and options buttons join the bottom-centre row at full hexagon size; the rest of
# the reticule stays at the standard size (and is removed in intAddReticule on Android).
edit(H, '''		button.setGeometry(button.x(), button.y(), image->Width / 2, image->Height / 2);
''', '''#if defined(WZ_OS_ANDROID)
		if (button.id == IDRET_INTEL_MAP || button.id == IDRET_OPTIONS)
		{
			button.setGeometry(button.x(), button.y(), ANDROID_HEX_W, ANDROID_HEX_H);
		}
		else
#endif
		button.setGeometry(button.x(), button.y(), image->Width / 2, image->Height / 2);
''')

# ---------------------------------------------------------------- align-to-north button in spectate
# Two-finger twisting is how the view rotates on a touchscreen, and it fires without intent.
# A button that snaps the view back to north belongs between the stats and options buttons.
after(T, '#include "multiplay.h"\n', '#if defined(WZ_OS_ANDROID)\n#include "display3d.h" // playerPos\n#include "warcam.h" // camInformOfRotation\n#include "lib/widget/paragraph.h" // WzCachedText\n#endif\n')
edit(T, '''static std::shared_ptr<W_SCREEN> statsOverlay = nullptr;
static std::shared_ptr<W_BUTTON> specStatsButton = nullptr;
''', '''static std::shared_ptr<W_SCREEN> statsOverlay = nullptr;
static std::shared_ptr<W_BUTTON> specStatsButton = nullptr;
#if defined(WZ_OS_ANDROID)
static std::shared_ptr<W_BUTTON> specNorthButton = nullptr;

static void alignViewToNorth()
{
	playerPos.r.y = 0;
	playerPos.r.z = 0;
	Vector3i rotation(playerPos.r.x, playerPos.r.y, playerPos.r.z);
	camInformOfRotation(&rotation);
}

static void displaySpecNorthButton(WIDGET *psWidget, UDWORD xOffset, UDWORD yOffset)
{
	if (bDisplayMultiJoiningStatus)
	{
		return;
	}
	const int x0 = xOffset + psWidget->x();
	const int y0 = yOffset + psWidget->y();
	const int w = psWidget->width();
	const int h = psWidget->height();
	const bool isDown = (psWidget->getState() & (WBUT_DOWN | WBUT_LOCK | WBUT_CLICKLOCK)) != 0;
	const bool isHighlight = (psWidget->getState() & WBUT_HIGHLIGHT) != 0;
	// Blue hexagon like the stats button
	iV_DrawImageTint(IntImages, isDown ? IMAGE_RETICULE_BUTDOWN : IMAGE_RETICULE_GREY, x0, y0, pal_RGBA(130, 141, 241, 255), Vector2f(w, h));
	if (isHighlight)
	{
		iV_DrawImageTint(IntImages, IMAGE_RETICULE_HILIGHT, x0 - 1, y0 - 1, WZCOL_WHITE, Vector2f(w + 2, h + 2));
	}
	// An "N" above an upward arrow, both centred inside the hexagon
	const PIELIGHT glyph = WZCOL_TEXT_BRIGHT;
	const int cx = x0 + w / 2;
	static WzCachedText wzNorthText(_("N"), font_regular_bold);
	const int textY = y0 + 5;
	wzNorthText->render(x0 + (w - wzNorthText->width()) / 2, textY, glyph);
	const int tipY = textY + wzNorthText->lineSize() + 3;
	const int headBottom = tipY + 11;
	const int botY = y0 + h - 8;
	std::vector<glm::ivec4> lines;
	for (int dx = -1; dx <= 1; ++dx)
	{
		lines.push_back({cx + dx, tipY, cx + dx, botY}); // shaft, 3 px wide
	}
	for (int d = 0; d <= 1; ++d)
	{
		lines.push_back({cx, tipY + d, cx - 11, headBottom + d}); // arrow head
		lines.push_back({cx, tipY + d, cx + 11, headBottom + d});
	}
	iV_Lines(lines, glyph);
}
#endif
''')
edit(T, '''		// Add the spec stats button
		if (showButton && !specStatsButton)
		{
''', '''#if defined(WZ_OS_ANDROID)
		// Add the align-to-north button: middle of the bottom-centre row [stats][north][options]
		if (showButton && !specNorthButton)
		{
			specNorthButton = std::make_shared<W_BUTTON>();
			specNorthButton->setTip(_("Align to North"));
			specNorthButton->displayFunction = displaySpecNorthButton;
			specNorthButton->addOnClickHandler([](W_BUTTON& button){
				widgScheduleTask([](){
					alignViewToNorth();
				});
			});
			specNorthButton->setCustomHitTest([](const WIDGET *psWidget, int x, int y) -> bool {
				if (bDisplayMultiJoiningStatus)
				{
					// effectively: make this unclickable until the game actually starts
					return false;
				}
				return true; // revert back to default hit-testing behavior
			});
			// Second of the centred bottom row [stats][north][options][intel]
			specNorthButton->setCalcLayout([](WIDGET *psWidget) {
				psWidget->setGeometry(ANDROID_HEX_ROW_X0(screenWidth) + (ANDROID_HEX_W + ANDROID_HEX_GAP), ANDROID_HEX_ROW_Y0(screenHeight), ANDROID_HEX_W, ANDROID_HEX_H);
			});
			psWScreen->psForm->attach(specNorthButton);
		}
#endif
		// Add the spec stats button
		if (showButton && !specStatsButton)
		{
''')
# Same layer as the options and intelligence buttons, not on the stats overlay
edit(T, '''			statsOverlay->psForm->attach(specStatsButton);
''', '''#if defined(WZ_OS_ANDROID)
			psWScreen->psForm->attach(specStatsButton);
#else
			statsOverlay->psForm->attach(specStatsButton);
#endif
''')
edit(T, '''			specStatsButton->addOnClickHandler([](W_BUTTON& button){
				widgScheduleTask([](){
					specStatsViewCreate();
				});
			});
''', '''#if defined(WZ_OS_ANDROID)
			// Keep the button visible. A click opens the stats panel, and a second click closes it.
			specStatsButton->addOnClickHandler([](W_BUTTON& button){
				widgScheduleTask([](){
					specToggleOverlays();
				});
			});
#else
			specStatsButton->addOnClickHandler([](W_BUTTON& button){
				widgScheduleTask([](){
					specStatsViewCreate();
				});
			});
#endif
''')
edit(T, '''	// Hide the spec stats button
	if (specStatsButton)
	{
		specStatsButton->hide();
	}
''', '''#if !defined(WZ_OS_ANDROID)
	// Hide the spec stats button
	if (specStatsButton)
	{
		specStatsButton->hide();
	}
#endif
''')
edit(T, '''public:
	virtual void display(int xOffset, int yOffset) override;
	virtual void geometryChanged() override;
	virtual int32_t idealWidth() override;
	virtual int32_t idealHeight() override;
''', '''public:
	virtual void display(int xOffset, int yOffset) override;
	virtual void geometryChanged() override;
	virtual int32_t idealWidth() override;
	virtual int32_t idealHeight() override;
#if defined(WZ_OS_ANDROID)
	virtual std::shared_ptr<WIDGET> findMouseTargetRecursive(W_CONTEXT *psContext, WIDGET_KEY key, bool wasPressed) override;
#endif
''')
edit(T, '''SpectatorStatsView::SpectatorStatsView()
: W_FORM()
{ }
''', '''SpectatorStatsView::SpectatorStatsView()
: W_FORM()
{ }

#if defined(WZ_OS_ANDROID)
std::shared_ptr<WIDGET> SpectatorStatsView::findMouseTargetRecursive(W_CONTEXT *psContext, WIDGET_KEY key, bool wasPressed)
{
	if (key == WKEY_PRIMARY && wasPressed && getFormState() != FormState::MINIMIZED)
	{
		// Keep the minimize and close buttons clickable.
		W_CONTEXT shiftedContext(psContext);
		shiftedContext.mx = psContext->mx - x();
		shiftedContext.my = psContext->my - y();
		shiftedContext.xOffset = psContext->xOffset + x();
		shiftedContext.yOffset = psContext->yOffset + y();
		for (auto i = children().size(); i--;)
		{
			const auto& child = children()[i];
			if (child->type != WIDG_BUTTON || !child->visible())
			{
				continue;
			}
			if (!child->geometry().contains(shiftedContext.mx, shiftedContext.my))
			{
				continue;
			}
			auto target = child->findMouseTargetRecursive(&shiftedContext, key, wasPressed);
			if (target)
			{
				*psContext = shiftedContext;
				return target;
			}
		}
		// Start dragging from any other point in the panel, including the stats table.
		return shared_from_this();
	}
	return W_FORM::findMouseTargetRecursive(psContext, key, wasPressed);
}
#endif
''')
edit(T, '''bool specStatsViewShutdown()
{
	if (statsOverlay)
	{
		widgRemoveOverlayScreen(statsOverlay);
	}
	specStatsViewClose();
	specStatsButton = nullptr; // widget is owned by parent form, so will be detached / destroyed there as long as we don't keep a ref
	statsOverlay = nullptr;
	return true;
}
''', '''bool specStatsViewShutdown()
{
	if (statsOverlay)
	{
		widgRemoveOverlayScreen(statsOverlay);
	}
	specStatsViewClose();
	specStatsButton = nullptr; // widget is owned by parent form, so will be detached / destroyed there as long as we don't keep a ref
#if defined(WZ_OS_ANDROID)
	specNorthButton = nullptr;
#endif
	statsOverlay = nullptr;
	return true;
}
''')
# cannot be joined, and most of them are leftovers on autohosts.
edit('src/titleui/widgets/gamebrowserform.cpp', '\tbool filterEmpty = false;\n', '''#if defined(WZ_OS_ANDROID)
	bool filterEmpty = true;
#else
	bool filterEmpty = false;
#endif
''')

# The player stats button sits in a corner where a stylus cannot reach comfortably on a phone;
# park it at the bottom centre of the screen instead, at twice the icon size.
T = 'src/spectatorwidgets.cpp'
edit(T, '''			specStatsButton->displayFunction = displayLargeSpecStatsButton;
			x = 2; // not 0: touchcontrols.cpp parks the mouse at 0, 0, where it must not bring up the tooltip
			y = 2;
			width = width * SPEC_STATS_ICON_SCALE + 2 * SPEC_STATS_ICON_X;
			height = height * SPEC_STATS_ICON_SCALE + 2 * SPEC_STATS_ICON_Y;
#endif
			specStatsButton->setGeometry(x, y, width, height);
''', '''			specStatsButton->displayFunction = displayLargeSpecStatsButton;
			// Leftmost of the centred bottom row [stats][north][options][intel].
			// Re-run on screen size / display scale changes, like the options and intel buttons.
			specStatsButton->setCalcLayout([](WIDGET *psWidget) {
				// Not the very bottom edge: touchcontrols.cpp parks the mouse at 0, 0, where it must not bring up the tooltip.
				psWidget->setGeometry(ANDROID_HEX_ROW_X0(screenWidth), ANDROID_HEX_ROW_Y0(screenHeight), ANDROID_HEX_W, ANDROID_HEX_H);
			});
#else
			specStatsButton->setGeometry(x, y, width, height);
#endif
''')
after(T, '#include "multiplay.h"\n', '#include "lib/ivis_opengl/screen.h"\n')

# ---------------------------------------------------------------- in-game options button: bottom centre, 1.5x
# Curved phone corners make the top-right options button unreachable; park it next to the
# player stats button at the bottom centre instead, 1.5 times the size.
H = 'src/hci.cpp'
# 1.5x applies to the in-game options button only. setReticuleButtonDimensions is shared by
# every reticule button (the bottom-left hexagons), so scaling it there would scale them all.
edit(H, '''		psWScreen->psForm->attach(button);
		setReticuleButtonDimensions(*button, "image_ingameoptions_up.png");
''', '''		psWScreen->psForm->attach(button);
		setReticuleButtonDimensions(*button, "image_ingameoptions_up.png");
''')
edit(H, '''			int w = psWidget->width();
			int h = psWidget->height();
			int x0 = screenWidth - (w + psIngameOptButton->getMarginX());
			int y0 = psIngameOptButton->getMarginTop();
			psWidget->setGeometry(x0, y0, w, h);
''', '''			int w = psWidget->width();
			int h = psWidget->height();
#if defined(WZ_OS_ANDROID)
			// Third of the centred bottom row [stats][north][options][intel]
			int x0 = ANDROID_HEX_ROW_X0(screenWidth) + 2 * (ANDROID_HEX_W + ANDROID_HEX_GAP);
			int y0 = ANDROID_HEX_ROW_Y0(screenHeight);
#else
			int x0 = screenWidth - (w + psIngameOptButton->getMarginX());
			int y0 = psIngameOptButton->getMarginTop();
#endif
			psWidget->setGeometry(x0, y0, w, h);
''')

# The bottom-left reticule is gone on Android except the intelligence display button, which
# joins the bottom-centre hexagon row.
edit(H, '''\tfor (int i = 0; i < NUMRETBUTS; i++)
\t{
\t\t// Set the x,y members of a button widget initialiser
\t\t//
\t\t/* Default button data */
\t\tW_BUTINIT sButInit;''', '''\tfor (int i = 0; i < NUMRETBUTS; i++)
\t{
#if defined(WZ_OS_ANDROID)
\t\t// Only the intelligence display button stays; the rest of the bottom-left reticule
\t\t// takes screen space a phone cannot spare.
\t\tif (ReticuleEnabled[i].id != IDRET_INTEL_MAP)
\t\t{
\t\t\tcontinue;
\t\t}
#endif
\t\t// Set the x,y members of a button widget initialiser
\t\t//
\t\t/* Default button data */
\t\tW_BUTINIT sButInit;''')
# The reticule form holds the intel button; it must contain the button's rectangle or the
# parent hit-test rejects the click before the button is ever tested. On Android the form
# becomes exactly the intel button's slot in the bottom-centre row, and its window frame is
# not drawn: the form would paint a blue box behind the hexagon.
before(H, '/* Add the reticule widgets to the widget screen */\n', '''#if defined(WZ_OS_ANDROID)
static void androidNoDisplay(WIDGET *, UDWORD, UDWORD) {}
#endif
''')
edit(H, '''\tretForm->setCalcLayout(LAMBDA_CALCLAYOUT_SIMPLE({
\t\tpsWidget->setGeometry(RET_X, RET_Y, RET_FORMWIDTH, RET_FORMHEIGHT);
\t}));
''', '''\tretForm->setCalcLayout(LAMBDA_CALCLAYOUT_SIMPLE({
#if defined(WZ_OS_ANDROID)
\t\tpsWidget->setGeometry(ANDROID_HEX_ROW_X0(screenWidth) + 3 * (ANDROID_HEX_W + ANDROID_HEX_GAP), ANDROID_HEX_ROW_Y0(screenHeight), ANDROID_HEX_W, ANDROID_HEX_H);
#else
\t\tpsWidget->setGeometry(RET_X, RET_Y, RET_FORMWIDTH, RET_FORMHEIGHT);
#endif
\t}));
#if defined(WZ_OS_ANDROID)
\tretForm->displayFunction = androidNoDisplay; // no blue frame behind the intel button
#endif
''')
edit(H, '''\t\telse
\t\t{
\t\t\tsetReticuleButtonDimensions(*retbutstats[i].button, retbutstats[i].filename);
\t\t}
\t}
\tReticuleUp = true;''', '''\t\telse
\t\t{
\t\t\tsetReticuleButtonDimensions(*retbutstats[i].button, retbutstats[i].filename);
#if defined(WZ_OS_ANDROID)
\t\t\t// The form is the intel button's slot in the bottom-centre row; the button fills it.
\t\t\tretbutstats[i].button->setCalcLayout([](WIDGET *psWidget) {
\t\t\t\tpsWidget->setGeometry(0, 0, ANDROID_HEX_W, ANDROID_HEX_H);
\t\t\t});
#endif
\t\t}
\t}
\tReticuleUp = true;''')

# The intelligence button toggles the F5 intelligence screen on Android.
edit(H, '''//sets up the Intelligence Screen as far as the interface is concerned
void addIntelScreen()
{
\tif (intMode == INT_INTELMAP)
\t{
\t\t// screen is already up - do nothing
\t\treturn;
\t}
''', '''//sets up the Intelligence Screen as far as the interface is concerned
void addIntelScreen()
{
#if defined(WZ_OS_ANDROID)
\tif (intMode == INT_INTELMAP)
\t{
\t\t// A second press of the intelligence button closes the intelligence screen.
\t\tintResetScreen(false);
\t\treturn;
\t}
#else
\tif (intMode == INT_INTELMAP)
\t{
\t\t// screen is already up - do nothing
\t\treturn;
\t}
#endif
''')

# ---------------------------------------------------------------- chat input bar: top of the box, 1.5x tall
# The on-screen keyboard covers the bottom of the screen, where the input bar used to be.
W = 'src/multiint.cpp'
edit(W, '''	auto messagesHeight = height() - MULTIOP_CHATEDITAREA_HEIGHT - 1;
	messages->setGeometry(1, 1, width() - 2, messagesHeight);

	int messageEditAreaY0 = messages->y() + messagesHeight + MULTIOP_CHATEDITAREA_INSET;
''', '''#if defined(WZ_OS_ANDROID)
	// Android: the edit area sits at the top, out of the on-screen keyboard's way
	constexpr int CHATEDITH = MULTIOP_CHATEDITH + MULTIOP_CHATEDITH / 2; // 1.5x for fingers
	constexpr int EDITAREA_HEIGHT = CHATEDITH + (MULTIOP_CHATEDITAREA_INSET * 2);
	auto messagesHeight = height() - EDITAREA_HEIGHT - 1;
	messages->setGeometry(1, 1 + EDITAREA_HEIGHT, width() - 2, messagesHeight);

	int messageEditAreaY0 = 1 + MULTIOP_CHATEDITAREA_INSET;
#else
	auto messagesHeight = height() - MULTIOP_CHATEDITAREA_HEIGHT - 1;
	messages->setGeometry(1, 1, width() - 2, messagesHeight);

	int messageEditAreaY0 = messages->y() + messagesHeight + MULTIOP_CHATEDITAREA_INSET;
#endif
''')
edit(W, '''	quickChatButton->setGeometry(MULTIOP_CHATEDITAREA_INSET, messageEditAreaY0, quickChatButton->width(), MULTIOP_CHATEDITH);
	if (optionsButton)
	{
		optionsButton->setGeometry(width() - MULTIOP_CHATEDITAREA_INSET - optionsButton->width(), messageEditAreaY0, optionsButton->width(), MULTIOP_CHATEDITH);
	}
	int buttonsWidth = quickChatButton->width() + ((optionsButton) ? optionsButton->width() : 0);

	int chatEditBoxWidth = width() - (MULTIOP_CHATEDITAREA_INSET * 2) - buttonsWidth - (MULTIOP_CHATEDITAREA_INTERNAL_PADDING * 2);
	editBox->setGeometry(quickChatButton->x() + quickChatButton->width() + MULTIOP_CHATEDITAREA_INTERNAL_PADDING, messageEditAreaY0, chatEditBoxWidth, MULTIOP_CHATEDITH);
''', '''#if defined(WZ_OS_ANDROID)
	quickChatButton->setGeometry(MULTIOP_CHATEDITAREA_INSET, messageEditAreaY0, quickChatButton->width(), CHATEDITH);
	if (optionsButton)
	{
		optionsButton->setGeometry(width() - MULTIOP_CHATEDITAREA_INSET - optionsButton->width(), messageEditAreaY0, optionsButton->width(), CHATEDITH);
	}
	int buttonsWidth = quickChatButton->width() + ((optionsButton) ? optionsButton->width() : 0);

	int chatEditBoxWidth = width() - (MULTIOP_CHATEDITAREA_INSET * 2) - buttonsWidth - (MULTIOP_CHATEDITAREA_INTERNAL_PADDING * 2);
	editBox->setGeometry(quickChatButton->x() + quickChatButton->width() + MULTIOP_CHATEDITAREA_INTERNAL_PADDING, messageEditAreaY0, chatEditBoxWidth, CHATEDITH);
#else
	quickChatButton->setGeometry(MULTIOP_CHATEDITAREA_INSET, messageEditAreaY0, quickChatButton->width(), MULTIOP_CHATEDITH);
	if (optionsButton)
	{
		optionsButton->setGeometry(width() - MULTIOP_CHATEDITAREA_INSET - optionsButton->width(), messageEditAreaY0, optionsButton->width(), MULTIOP_CHATEDITH);
	}
	int buttonsWidth = quickChatButton->width() + ((optionsButton) ? optionsButton->width() : 0);

	int chatEditBoxWidth = width() - (MULTIOP_CHATEDITAREA_INSET * 2) - buttonsWidth - (MULTIOP_CHATEDITAREA_INTERNAL_PADDING * 2);
	editBox->setGeometry(quickChatButton->x() + quickChatButton->width() + MULTIOP_CHATEDITAREA_INTERNAL_PADDING, messageEditAreaY0, chatEditBoxWidth, MULTIOP_CHATEDITH);
#endif
''')
# The dividing line and background fill belong under the edit area wherever it is
edit(W, '''	// draws the line at the bottom of the multiplayer join dialog separating the chat
	// box from the input area
	int messageEditAreaY0 = y0 + messages->y() + messages->height();
	int messageEditAreaX0 = x0;

	pie_UniTransBoxFill(messageEditAreaX0 + 1, messageEditAreaY0, messageEditAreaX0 + width() - 1, y0 + height() - 1, pal_RGBA(0,0,100,80));

	iV_Line(messageEditAreaX0 + 1, messageEditAreaY0, messageEditAreaX0 + width() - 1, messageEditAreaY0, WZCOL_FORM_DARK);
''', '''	// draws the line at the bottom of the multiplayer join dialog separating the chat
	// box from the input area
	int messageEditAreaY0 = y0 + messages->y() + messages->height();
	int messageEditAreaX0 = x0;

	pie_UniTransBoxFill(messageEditAreaX0 + 1, messageEditAreaY0, messageEditAreaX0 + width() - 1, y0 + height() - 1, pal_RGBA(0,0,100,80));

	iV_Line(messageEditAreaX0 + 1, messageEditAreaY0, messageEditAreaX0 + width() - 1, messageEditAreaY0, WZCOL_FORM_DARK);
#if defined(WZ_OS_ANDROID)
	// Android: the edit area is at the top, so fill and line there instead
	constexpr int DISPLAY_CHATEDITH = MULTIOP_CHATEDITH + MULTIOP_CHATEDITH / 2;
	int editAreaFillY1 = y0 + 1 + DISPLAY_CHATEDITH + (MULTIOP_CHATEDITAREA_INSET * 2);
	pie_UniTransBoxFill(x0 + 1, y0 + 1, x0 + width() - 1, editAreaFillY1, pal_RGBA(0,0,100,80));
	iV_Line(x0 + 1, editAreaFillY1, x0 + width() - 1, editAreaFillY1, WZCOL_FORM_DARK);
#endif
''')

# ---------------------------------------------------------------- choosers and the spectator slot button
M = 'src/multiint.cpp'
# The colour chooser keeps its full size; upstream derives it from the row height
edit(M, 'MULTIOP_PLAYERHEIGHT*2-8', '38*2-8')
edit(M, 'PLAYERBOX_X0,  MULTIOP_PLAYERHEIGHT, // x, y', 'PLAYERBOX_X0,  38, // x, y')
# No room below ten compact rows, so the button follows the last spectator
before(M, '\t\t\t// spectator add button should be visible\n',
       ANDROID + '\t\t\tspectatorAddButton->setGeometry(PLAYERBOX_X0, playerBoxHeight(numSlotsDisplayed), MULTIOP_PLAYERWIDTH, MULTIOP_PLAYERHEIGHT);\n#endif\n')
before(M, '\tcache.wzText.setText(displayText, font_regular);\n\tcache.wzText.render(x + 10, y + 22, textColor);\n}\n\nint difficultyIcon', ANDROID +
       '\tif (psWidget->height() == MULTIOP_PLAYERHEIGHT)\n\t{\n\t\tcache.wzText.setText(displayText, font_small);\n'
       '\t\tcache.wzText.render(x + 10, y + (psWidget->height() - cache.wzText.lineSize()) / 2 - cache.wzText.aboveBase(), textColor);\n'
       '\t\treturn;\n\t}\n#endif\n')
before(M, '\tiV_DrawImage(FrontImages, difficultyIcon(j), x + 5, y + 5);\n', ANDROID +
       '\tiV_DrawImageFileAnisotropic(FrontImages, difficultyIcon(j), x + 5, y, Vector2f(13, 13));\n'
       '\tcache.wzDifficultyText.setText(gettext(difficultyList[j]), font_small);\n'
       '\tcache.wzDifficultyText.render(x + 24, y + (psWidget->height() - cache.wzDifficultyText.lineSize()) / 2 - cache.wzDifficultyText.aboveBase(), WZCOL_FORM_TEXT);\n'
       '\treturn;\n#endif\n')
written = [path for path, text in pending.items() if write_if_changed(os.path.join(tree, path), text.encode('utf-8'))]
for root, _, files in os.walk(overlay):
    for name in files:
        source = os.path.join(root, name)
        path = os.path.relpath(source, overlay)
        with open(source, 'rb') as f:
            if write_if_changed(os.path.join(tree, path), f.read()):
                written.append(path)
# Undo edits from an earlier version of this script that are gone from this one
changed = subprocess.run(['git', '-C', tree, 'diff', '--name-only'], check=True, stdout=subprocess.PIPE).stdout.decode().split()
for path in set(changed) - set(pending):
    subprocess.run(['git', '-C', tree, 'checkout', '-q', '--', path], check=True)
    written.append(path)
print(f'{len(pending)} files patched, {len(written)} changed on disk: {" ".join(sorted(written))}')
