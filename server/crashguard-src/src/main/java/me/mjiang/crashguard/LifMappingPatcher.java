package me.mjiang.crashguard;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import java.lang.reflect.Method;

public final class LifMappingPatcher {
    private static final Logger LOGGER = LoggerFactory.getLogger("McEdgeCrashGuard");

    private LifMappingPatcher() {}

    public static void applyIfPresent(String sideLabel) {
        try {
            Class<?> reg = Class.forName("net.pitan76.littleintermediaryfallback.asm.MappingRegistry");
            Method addClass = reg.getMethod("addClass", String.class, String.class);
            Method addField = reg.getMethod("addField", String.class, String.class, String.class);
            Method addMethod = reg.getMethod("addMethod", String.class, String.class, String.class);

            String[][] classes = new String[][]{
                {"net/minecraft/class_1922", "net/minecraft/world/level/BlockGetter"},
                {"net/minecraft/class_2350$class_2351", "net/minecraft/core/Direction$Axis"},
                {"net/minecraft/class_2470", "net/minecraft/world/level/block/Rotation"},
                {"net/minecraft/class_2741", "net/minecraft/world/level/block/state/properties/BlockStateProperties"},
                {"net/minecraft/class_2742", "net/minecraft/world/level/block/state/properties/BedPart"},
                {"net/minecraft/class_2745", "net/minecraft/world/level/block/state/properties/ChestType"},
                {"net/minecraft/class_2750", "net/minecraft/world/level/block/state/properties/DoorHingeSide"},
                {"net/minecraft/class_2754", "net/minecraft/world/level/block/state/properties/EnumProperty"},
                {"net/minecraft/class_2756", "net/minecraft/world/level/block/state/properties/DoubleBlockHalf"},
                {"net/minecraft/class_2764", "net/minecraft/world/level/block/state/properties/PistonType"},
                {"net/minecraft/class_2771", "net/minecraft/world/level/block/state/properties/SlabType"},
                {"net/minecraft/class_3965", "net/minecraft/world/phys/BlockHitResult"}
            };
            for (String[] c : classes) {
                addClass.invoke(null, c[0], c[1]);
            }

            String[][] fields = new String[][]{
                {"net/minecraft/class_2741", "field_12483", "BED_PART"},
                {"net/minecraft/class_2741", "field_12485", "SLAB_TYPE"},
                {"net/minecraft/class_2741", "field_12492", "PISTON_TYPE"},
                {"net/minecraft/class_2741", "field_12496", "AXIS"},
                {"net/minecraft/class_2741", "field_12506", "CHEST_TYPE"},
                {"net/minecraft/class_2741", "field_12520", "DOOR_HINGE"},
                {"net/minecraft/class_2741", "field_12529", "HORIZONTAL_AXIS"},
                {"net/minecraft/class_2741", "field_12533", "DOUBLE_BLOCK_HALF"},
                {"net/minecraft/class_1703", "field_7761", "slots"},
                {"net/minecraft/class_1735", "field_7871", "container"}
            };
            for (String[] f : fields) {
                addField.invoke(null, f[0], f[1], f[2]);
            }

            String[][] methods = new String[][]{
                {"net/minecraft/class_2487", "method_10551", "remove"},
                {"net/minecraft/class_1735", "method_7675", "getMaxStackSize"},
                {"net/minecraft/class_2540", "method_10816", "readVarInt"},
                {"net/minecraft/class_2540", "method_19772", "readUtf"}
            };
            for (String[] m : methods) {
                addMethod.invoke(null, m[0], m[1], m[2]);
            }

            LOGGER.info("[McEdgeCrashGuard:{}] Patched LittleIntermediaryFallback MappingRegistry (+12 classes, +10 fields, +4 methods for MC 26.3 Mojmap).", sideLabel);
        } catch (ClassNotFoundException ignored) {
            // Pure vanilla / crossplay server without MCPitanLib - normal no-op
        } catch (Throwable t) {
            LOGGER.warn("[McEdgeCrashGuard:{}] Unexpected error patching MappingRegistry: {}", sideLabel, t.toString());
        }
    }
}
