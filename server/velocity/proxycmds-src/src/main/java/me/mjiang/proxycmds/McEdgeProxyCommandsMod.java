package me.mjiang.proxycmds;

import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;

public final class McEdgeProxyCommandsMod implements DedicatedServerModInitializer {
    @Override
    public void onInitializeServer() {
        String[] proxyLiterals = new String[]{"hub", "crossplay", "hutu", "ind", "industrial", "gongye", "twin", "cluster"};
        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> {
            for (String cmd : proxyLiterals) {
                if (dispatcher.getRoot().getChild(cmd) == null) {
                    dispatcher.register(Commands.literal(cmd).executes(ctx -> {
                        ctx.getSource().sendSuccess(() -> Component.literal("§7[双子服] 请通过统一 Velocity 网关端口 (:25565) 执行跨服指令 /" + cmd), false);
                        return 1;
                    }));
                }
            }
        });
    }
}
