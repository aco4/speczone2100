// SPDX-License-Identifier: GPL-2.0-or-later
package app.speczone2100;

import android.content.Intent;
import android.os.Process;
import android.util.Log;

import org.libsdl.app.SDLActivity;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

/** Runs the engine. */
public class GameActivity extends SDLActivity {
    private static final String TAG = "Speczone";

    /** Optional: go straight to a game, given as an address or as a lobby game number. */
    static final String EXTRA_SPECTATE = "spectate";
    static final String EXTRA_LOBBY_SPECTATE = "lobbyspectate";
    static final String[] EXTRAS = {EXTRA_SPECTATE, EXTRA_LOBBY_SPECTATE};

    private static final Pattern HOST_AND_PORT =
            Pattern.compile("(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252})|\\[[0-9A-Fa-f:.]{2,45}\\])(?::[0-9]{1,5})?");
    private static final Pattern LOBBY_GAME_ID = Pattern.compile("[A-Za-z0-9-]{1,64}");

    @Override
    protected String[] getLibraries() {
        return new String[] {"c++_shared", "openal", "SDL3", "main"};
    }

    @Override
    protected String[] getArguments() {
        List<String> arguments = new ArrayList<>();
        addArgument(arguments, EXTRA_SPECTATE, HOST_AND_PORT);
        if (arguments.isEmpty()) {
            addArgument(arguments, EXTRA_LOBBY_SPECTATE, LOBBY_GAME_ID);
        }
        return arguments.toArray(new String[0]);
    }

    private void addArgument(List<String> arguments, String name, Pattern allowed) {
        String value = getIntent().getStringExtra(name);
        if (value == null) {
            return;
        }
        if (allowed.matcher(value).matches()) {
            arguments.add("--" + name + "=" + value);
        } else {
            Log.w(TAG, "Ignoring malformed " + name);
        }
    }

    /** Called by the engine, from its own thread. */
    @SuppressWarnings("unused")
    public void setConnectedToGame(boolean connected) {
        runOnUiThread(() -> {
            Intent service = new Intent(this, MatchService.class);
            try {
                if (connected) {
                    startForegroundService(service);
                } else {
                    // Not stopService(): that crashes the app if the service has not got going yet
                    startService(service.setAction(MatchService.ACTION_STOP));
                }
            } catch (IllegalStateException e) {
                // The app already went to the background. The game goes on for as long as Android lets it.
                Log.w(TAG, "Could not start the match service", e);
            }
        });
    }

    @Override
    protected void onDestroy() {
        final boolean finishing = isFinishing();
        stopService(new Intent(this, MatchService.class));
        super.onDestroy();
        if (finishing) {
            // The engine keeps state in globals: the next start needs a fresh process
            Process.killProcess(Process.myPid());
        }
    }
}
