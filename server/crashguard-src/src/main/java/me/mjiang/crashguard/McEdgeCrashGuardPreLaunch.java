package me.mjiang.crashguard;

import net.fabricmc.loader.api.entrypoint.PreLaunchEntrypoint;

public final class McEdgeCrashGuardPreLaunch implements PreLaunchEntrypoint {
    @Override
    public void onPreLaunch() {
        LifMappingPatcher.applyIfPresent("server");
    }
}
