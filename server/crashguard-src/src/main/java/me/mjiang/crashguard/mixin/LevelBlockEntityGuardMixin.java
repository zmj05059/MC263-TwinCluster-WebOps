package me.mjiang.crashguard.mixin;

import me.mjiang.crashguard.CrashGuardRateLimiter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.TickingBlockEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

@Mixin(Level.class)
public abstract class LevelBlockEntityGuardMixin {

    @Redirect(
        method = "tickBlockEntities",
        at = @At(
            value = "INVOKE",
            target = "Lnet/minecraft/world/level/block/entity/TickingBlockEntity;tick()V"
        )
    )
    private void mcedgeSafeBlockEntityTick(TickingBlockEntity ticker) {
        try {
            ticker.tick();
        } catch (Throwable t) {
            String posStr = "unknown";
            String typeStr = "unknown";
            try {
                posStr = String.valueOf(ticker.getPos());
                typeStr = String.valueOf(ticker.getType());
            } catch (Throwable ignored) {
            }
            if (CrashGuardRateLimiter.shouldLog("be:" + typeStr + ":" + posStr, 10000L)) {
                CrashGuardRateLimiter.LOGGER.warn("[McEdgeCrashGuard] Isolated faulty BlockEntity tick at {} ({}): {}",
                        posStr, typeStr, t.toString());
            }
        }
    }
}
