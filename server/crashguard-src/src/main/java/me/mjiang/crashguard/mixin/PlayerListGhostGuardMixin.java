package me.mjiang.crashguard.mixin;

import me.mjiang.crashguard.CrashGuardRateLimiter;
import net.minecraft.network.Connection;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.CommonListenerCookie;
import net.minecraft.server.players.PlayerList;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

@Mixin(PlayerList.class)
public abstract class PlayerListGhostGuardMixin {

    @Shadow
    @Final
    private List<ServerPlayer> players;

    @Shadow
    @Final
    private Map<UUID, ServerPlayer> playersByUUID;

    @Shadow
    public abstract void remove(ServerPlayer player);

    @Inject(method = "disconnectAllPlayersWithProfile", at = @At("HEAD"))
    private void mcedgePurgeDeadGhostSessions(UUID uuid, CallbackInfoReturnable<Boolean> cir) {
        if (uuid == null) return;
        List<ServerPlayer> ghosts = new ArrayList<>();
        for (ServerPlayer sp : new ArrayList<>(this.players)) {
            if (uuid.equals(sp.getUUID()) && (sp.connection == null || !sp.connection.isAcceptingMessages())) {
                ghosts.add(sp);
            }
        }
        ServerPlayer mapped = this.playersByUUID.get(uuid);
        if (mapped != null && (mapped.connection == null || !mapped.connection.isAcceptingMessages()) && !ghosts.contains(mapped)) {
            ghosts.add(mapped);
        }
        for (ServerPlayer ghost : ghosts) {
            CrashGuardRateLimiter.LOGGER.warn("[McEdgeCrashGuard] Purging stale closed ghost session for {} ({}) to prevent 30s login hang.",
                    ghost.getScoreboardName(), uuid);
            try {
                this.remove(ghost);
            } catch (Throwable ignored) {
            }
            this.players.remove(ghost);
            this.playersByUUID.remove(uuid, ghost);
        }
    }

    @Inject(method = "placeNewPlayer", at = @At("RETURN"))
    private void mcedgeCleanupAbortedMidLoginPlayer(Connection connection, ServerPlayer player, CommonListenerCookie cookie, CallbackInfo ci) {
        if (connection != null && !connection.isConnected() && player != null) {
            CrashGuardRateLimiter.LOGGER.warn("[McEdgeCrashGuard] Connection closed during placeNewPlayer for {}; removing immediately to prevent ghost player.",
                    player.getScoreboardName());
            try {
                this.remove(player);
            } catch (Throwable ignored) {
            }
            this.players.remove(player);
            this.playersByUUID.remove(player.getUUID(), player);
        }
    }
}
