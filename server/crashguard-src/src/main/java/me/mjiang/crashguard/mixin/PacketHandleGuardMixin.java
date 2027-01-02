package me.mjiang.crashguard.mixin;

import me.mjiang.crashguard.CrashGuardRateLimiter;
import net.minecraft.network.PacketListener;
import net.minecraft.network.chat.Component;
import net.minecraft.network.protocol.Packet;
import net.minecraft.server.RunningOnDifferentThreadException;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

@Mixin(targets = "net.minecraft.network.PacketProcessor$ListenerAndPacket")
public abstract class PacketHandleGuardMixin {

    @SuppressWarnings({"unchecked", "rawtypes"})
    @Redirect(
        method = "handle",
        at = @At(
            value = "INVOKE",
            target = "Lnet/minecraft/network/protocol/Packet;handle(Lnet/minecraft/network/PacketListener;)V"
        )
    )
    private void mcedgeSafePacketHandle(Packet packet, PacketListener listener) {
        try {
            packet.handle(listener);
        } catch (RunningOnDifferentThreadException rodte) {
            throw rodte;
        } catch (Throwable t) {
            String pktName = packet != null ? packet.getClass().getSimpleName() : "UnknownPacket";
            String playerName = "unknown";
            if (listener instanceof ServerGamePacketListenerImpl gl && gl.player != null) {
                ServerPlayer sp = gl.player;
                playerName = sp.getScoreboardName();
                try {
                    sp.inventoryMenu.sendAllDataToRemote();
                    if (sp.containerMenu != null && sp.containerMenu != sp.inventoryMenu) {
                        sp.containerMenu.sendAllDataToRemote();
                    }
                    sp.sendOverlayMessage(Component.literal("§e[双子服防崩装甲] §f已安全拦截异常方块/数据包动作 (" + pktName + ")，零掉线保护生效中！"));
                } catch (Throwable ignored) {
                }
            }
            if (CrashGuardRateLimiter.shouldLog("pkt:" + pktName + ":" + t.getClass().getName(), 5000L)) {
                CrashGuardRateLimiter.LOGGER.warn("[McEdgeCrashGuard] Isolated server packet fault (player={}, packet={}): {}",
                        playerName, pktName, t.toString(), t);
            }
        }
    }
}
