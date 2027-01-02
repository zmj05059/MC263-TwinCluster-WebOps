package me.mjiang.crashguard.mixin;

import io.netty.channel.ChannelHandlerContext;
import io.netty.handler.codec.DecoderException;
import me.mjiang.crashguard.CrashGuardRateLimiter;
import net.minecraft.network.Connection;
import net.minecraft.network.PacketListener;
import net.minecraft.network.SkipPacketException;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(Connection.class)
public abstract class ConnectionDecodeGuardMixin {

    @Shadow
    private volatile PacketListener packetListener;

    @Shadow
    private boolean handlingFault;

    private static boolean isPacketDecodeFault(Throwable t) {
        Throwable cur = t;
        int depth = 0;
        while (cur != null && depth++ < 6) {
            if (cur instanceof DecoderException) {
                return true;
            }
            String cn = cur.getClass().getName();
            if (cn.contains("DecoderException") || cn.contains("EncoderException")) {
                return true;
            }
            cur = cur.getCause();
        }
        return false;
    }

    @Inject(method = "exceptionCaught", at = @At("HEAD"), cancellable = true)
    private void mcedgePreventPlayDecodeKick(ChannelHandlerContext ctx, Throwable cause, CallbackInfo ci) {
        if (cause instanceof SkipPacketException) {
            return;
        }
        PacketListener listener = this.packetListener;
        if (listener instanceof ServerGamePacketListenerImpl gl && isPacketDecodeFault(cause)) {
            this.handlingFault = false;
            ServerPlayer sp = gl.player;
            String pName = sp != null ? sp.getScoreboardName() : "unknown";
            if (CrashGuardRateLimiter.shouldLog("decode:" + pName, 3000L)) {
                CrashGuardRateLimiter.LOGGER.warn("[McEdgeCrashGuard] Intercepted PLAY packet codec mismatch for {} (kept online without disconnect): {}",
                        pName, cause.toString());
            }
            if (sp != null) {
                MinecraftServer srv = sp.level().getServer();
                if (srv != null) {
                    srv.execute(() -> {
                        try {
                            if (sp.connection != null && sp.connection.isAcceptingMessages()) {
                                sp.inventoryMenu.sendAllDataToRemote();
                                if (sp.containerMenu != null && sp.containerMenu != sp.inventoryMenu) {
                                    sp.containerMenu.sendAllDataToRemote();
                                }
                                sp.sendOverlayMessage(Component.literal("§e[双子服防掉线保护] §f当前子服未注册该模组物品，已为您拦截掉线！输入 §6/ind §f可前往重工业核电主服使用。"));
                            }
                        } catch (Throwable ignored) {
                        }
                    });
                }
            }
            ci.cancel();
        }
    }
}
