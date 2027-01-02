package me.mjiang.crashguard;

import net.fabricmc.loader.api.entrypoint.PreLaunchEntrypoint;

public final class McEdgeClientGuardPreLaunch implements PreLaunchEntrypoint {
    @Override
    public void onPreLaunch() {
        LifMappingPatcher.applyIfPresent("client");
    }
}
