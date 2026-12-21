package me.mjiang.edgerouter;

import com.google.inject.Inject;
import com.velocitypowered.api.command.CommandManager;
import com.velocitypowered.api.command.CommandMeta;
import com.velocitypowered.api.command.SimpleCommand;
import com.velocitypowered.api.event.PostOrder;
import com.velocitypowered.api.event.Subscribe;
import com.velocitypowered.api.event.player.KickedFromServerEvent;
import com.velocitypowered.api.event.player.PlayerChatEvent;
import com.velocitypowered.api.event.player.PlayerChooseInitialServerEvent;
import com.velocitypowered.api.event.player.PlayerClientBrandEvent;
import com.velocitypowered.api.event.player.ServerPostConnectEvent;
import com.velocitypowered.api.event.proxy.ProxyInitializeEvent;
import com.velocitypowered.api.network.ProtocolVersion;
import com.velocitypowered.api.proxy.Player;
import com.velocitypowered.api.proxy.ProxyServer;
import com.velocitypowered.api.proxy.ServerConnection;
import com.velocitypowered.api.proxy.server.RegisteredServer;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.text.serializer.plain.PlainTextComponentSerializer;

import java.lang.reflect.Method;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;

/**
 * MC Edge Twin-Server Smart Compatibility & Bedrock/Java Router (Build 20261221.2)
 *
 * Capabilities:
 * 1. Mobile Bedrock (Geyser/Floodgate) -> direct to crossplay (:25566, 0 client mods required).
 * 2. Cross-Version PC Java (1.8 ~ 1.21.x, 26.1, 26.2, 26.4+ != 26.3 protocol 777) -> direct to crossplay
 *    (translated seamlessly via ViaFabric + ViaVersion + ViaBackwards + ViaRewind).
 * 3. Vanilla / Missing-Mod PC Java 26.3 -> if brand=="vanilla" or kicked during industrial configuration
 *    (missing Create/AlaIndustrial/EasyNPC/CC:Tweaked/etc.), automatically & seamlessly redirects to crossplay
 *    so any friend can immediately play on the same map without getting disconnected!
 * 4. Full 20261221 Modpack PC Java 26.3 -> joins industrial (:25567) by default, and can switch live between
 *    /hub (/crossplay) and /ind (/industrial) at any time, with bidirectional cross-server chat bridge.
 */
public final class McEdgeTwinRouter {
    private static final int PROTOCOL_MC_26_3 = ProtocolVersion.MINECRAFT_26_3.getProtocol();

    private final ProxyServer server;
    private final Map<UUID, String> clientBrands = new ConcurrentHashMap<>();
    private final Map<UUID, String> compatModeReasons = new ConcurrentHashMap<>();

    @Inject
    public McEdgeTwinRouter(ProxyServer server) {
        this.server = server;
    }

    private boolean isBedrockPlayer(Player player) {
        if (player.getUsername().startsWith(".")) {
            return true;
        }
        String brand = clientBrands.getOrDefault(player.getUniqueId(), player.getClientBrand());
        if (brand != null && brand.toLowerCase().contains("geyser")) {
            return true;
        }
        try {
            Class<?> fgClass = Class.forName("org.geysermc.floodgate.api.FloodgateApi");
            Object api = fgClass.getMethod("getInstance").invoke(null);
            Method isFg = fgClass.getMethod("isFloodgatePlayer", UUID.class);
            Object res = isFg.invoke(api, player.getUniqueId());
            if (res instanceof Boolean && (Boolean) res) {
                return true;
            }
        } catch (Throwable ignored) {
        }
        return false;
    }

    private boolean isCrossVersionJava(Player player) {
        if (isBedrockPlayer(player)) {
            return false;
        }
        return player.getProtocolVersion().getProtocol() != PROTOCOL_MC_26_3;
    }

    private boolean isPureVanillaBrand(Player player) {
        String brand = clientBrands.getOrDefault(player.getUniqueId(), player.getClientBrand());
        return brand != null && brand.trim().equalsIgnoreCase("vanilla");
    }

    @Subscribe
    public void onClientBrand(PlayerClientBrandEvent event) {
        if (event.getBrand() != null) {
            clientBrands.put(event.getPlayer().getUniqueId(), event.getBrand());
        }
    }

    @Subscribe
    public void onProxyInit(ProxyInitializeEvent event) {
        CommandManager cm = server.getCommandManager();

        CommandMeta hubMeta = cm.metaBuilder("hub").aliases("crossplay", "hutu").plugin(this).build();
        cm.register(hubMeta, (SimpleCommand) invocation -> {
            if (!(invocation.source() instanceof Player player)) {
                invocation.source().sendMessage(Component.text("仅限游戏内玩家执行跨服切换。", NamedTextColor.RED));
                return;
            }
            Optional<RegisteredServer> target = server.getServer("crossplay");
            if (target.isEmpty()) {
                player.sendMessage(Component.text("[双子服] 互通共生服尚未就绪。", NamedTextColor.RED));
                return;
            }
            if (player.getCurrentServer().map(s -> s.getServerInfo().getName().equals("crossplay")).orElse(false)) {
                player.sendMessage(Component.text("[双子服] 你当前已经在【全版本/零模组/手机电脑同图互通服】中！", NamedTextColor.YELLOW));
                return;
            }
            player.sendMessage(Component.text("[双子服] 正在传送至【全版本/手机电脑同图互通服 (crossplay)】...", NamedTextColor.AQUA));
            player.createConnectionRequest(target.get()).fireAndForget();
        });

        CommandMeta indMeta = cm.metaBuilder("ind").aliases("industrial", "gongye").plugin(this).build();
        cm.register(indMeta, (SimpleCommand) invocation -> {
            if (!(invocation.source() instanceof Player player)) {
                invocation.source().sendMessage(Component.text("仅限游戏内玩家执行跨服切换。", NamedTextColor.RED));
                return;
            }
            if (isBedrockPlayer(player)) {
                player.sendMessage(Component.text("[双子服] 手机基岩版暂不支持加载 PC 核电/机械动力专属客户端模组；请让电脑端好友输入 /hub 来到当前互通服与你同图游玩！", NamedTextColor.GOLD));
                return;
            }
            if (isCrossVersionJava(player)) {
                String ver = player.getProtocolVersion().getMostRecentSupportedVersion();
                player.sendMessage(Component.text("[双子服智能兼容] 您当前使用跨版本客户端 (" + ver + ")，可在当前【互通共生服】无障碍同图游玩！若需进入 26.3 重工业核电主服，请使用 26.3 整合包并运行目录内【一键同步服务器最新模组与配置】在线热更新.bat。", NamedTextColor.GOLD));
                return;
            }
            if (isPureVanillaBrand(player)) {
                player.sendMessage(Component.text("[双子服智能兼容] 检测到您当前为纯原版 (Vanilla) 无模组客户端，可在当前【互通共生服】无障碍同图联机！若需进入重工业核电主服，请运行整合包目录【一键同步服务器最新模组与配置】在线热更新.bat。", NamedTextColor.GOLD));
                return;
            }
            Optional<RegisteredServer> target = server.getServer("industrial");
            if (target.isEmpty()) {
                player.sendMessage(Component.text("[双子服] 重工业核电主服尚未就绪。", NamedTextColor.RED));
                return;
            }
            if (player.getCurrentServer().map(s -> s.getServerInfo().getName().equals("industrial")).orElse(false)) {
                player.sendMessage(Component.text("[双子服] 你当前已经在【重工业核电主服】中！", NamedTextColor.YELLOW));
                return;
            }
            player.sendMessage(Component.text("[双子服] 正在切入【重工业核电主服 (industrial)】...", NamedTextColor.GOLD));
            player.createConnectionRequest(target.get()).fireAndForget();
        });

        CommandMeta twinMeta = cm.metaBuilder("twin").aliases("cluster").plugin(this).build();
        cm.register(twinMeta, (SimpleCommand) invocation -> {
            int indCount = server.getServer("industrial").map(s -> s.getPlayersConnected().size()).orElse(0);
            int crossCount = server.getServer("crossplay").map(s -> s.getPlayersConnected().size()).orElse(0);
            invocation.source().sendMessage(Component.text(
                    "§b[双子服群组实时状态] §6重工业主服(industrial): §f" + indCount + "人 §8| §b全版本/基岩互通服(crossplay): §f" + crossCount + "人 §7(命令: /hub 互通服, /ind 工业服)"
            ));
        });
    }

    @Subscribe(order = PostOrder.FIRST)
    public void onChooseInitialServer(PlayerChooseInitialServerEvent event) {
        Player p = event.getPlayer();
        compatModeReasons.remove(p.getUniqueId());
        Optional<RegisteredServer> cross = server.getServer("crossplay");
        Optional<RegisteredServer> ind = server.getServer("industrial");

        if (isBedrockPlayer(p)) {
            cross.ifPresent(event::setInitialServer);
            return;
        }
        if (isCrossVersionJava(p) && cross.isPresent()) {
            String ver = p.getProtocolVersion().getMostRecentSupportedVersion();
            compatModeReasons.put(p.getUniqueId(), "跨版本兼容模式 (客户端 " + ver + " -> 服务端 26.3)");
            event.setInitialServer(cross.get());
            return;
        }
        if (isPureVanillaBrand(p) && cross.isPresent()) {
            compatModeReasons.put(p.getUniqueId(), "零模组原版兼容模式 (Vanilla 26.3)");
            event.setInitialServer(cross.get());
            return;
        }
        if (ind.isPresent()) {
            event.setInitialServer(ind.get());
        } else {
            cross.ifPresent(event::setInitialServer);
        }
    }

    @Subscribe(order = PostOrder.FIRST)
    public void onKicked(KickedFromServerEvent event) {
        String fromName = event.getServer().getServerInfo().getName();
        if (!"industrial".equals(fromName)) {
            return;
        }
        Optional<RegisteredServer> cross = server.getServer("crossplay");
        if (cross.isEmpty()) {
            return;
        }
        String reasonPlain = event.getServerKickReason()
                .map(c -> PlainTextComponentSerializer.plainText().serialize(c))
                .orElse("");
        String lower = reasonPlain.toLowerCase();
        if (lower.contains("ban") || lower.contains("封禁") || lower.contains("whitelist") || lower.contains("白名单")) {
            return;
        }

        Player p = event.getPlayer();
        boolean alreadyInCrossplay = p.getCurrentServer()
                .map(s -> "crossplay".equals(s.getServerInfo().getName()))
                .orElse(false);

        if (alreadyInCrossplay) {
            event.setResult(KickedFromServerEvent.Notify.create(Component.text(
                    "§e[双子服智能兼容] §c无法进入重工业主服（检测到客户端缺少对应工业模组或正在维护）。§a已安全保留在当前【互通共生服】继续联机！§7如需解锁重工业服，请退出游戏运行目录内 §b【一键同步服务器最新模组与配置】在线热更新.bat§7。"
            )));
            return;
        }

        compatModeReasons.put(p.getUniqueId(), "缺模组/旧整合包智能容错降级");
        event.setResult(KickedFromServerEvent.RedirectPlayer.create(
                cross.get(),
                Component.text("§b[双子服智能兼容] §e检测到客户端未安装完整 20261221 工业模组（或主服维护中），已自动无感为您切换至【全版本/零模组互通共生服】！", NamedTextColor.AQUA)
        ));
    }

    @Subscribe
    public void onPostConnect(ServerPostConnectEvent event) {
        Player p = event.getPlayer();
        boolean firstJoin = (event.getPreviousServer() == null);
        String curName = p.getCurrentServer().map(s -> s.getServerInfo().getName()).orElse("");
        boolean bedrock = isBedrockPlayer(p);
        String compatReason = compatModeReasons.remove(p.getUniqueId());

        server.getScheduler().buildTask(this, () -> {
            if (!p.isActive()) return;
            if ("industrial".equals(curName)) {
                p.sendMessage(Component.text("§b[双子服互通] §7当前位于 §6重工业核电主服§7；输入 §a/hub §7可一键前往 §b互通共生服 §7与手机基岩版/原版/跨版本好友同图联机！"));
            } else if ("crossplay".equals(curName)) {
                if (bedrock) {
                    p.sendMessage(Component.text("§b[基岩互通服] §a欢迎手机端进服！§7可用 §e/spawn §7主城、§e/sethome §7设家、§e/tpa §7互传、金锄头圈地；让电脑好友输入 §a/hub §7即可同图游玩！"));
                } else if (compatReason != null) {
                    p.sendMessage(Component.text("§b[双子服智能兼容] §a已通过【" + compatReason + "】无感进入互通共生服！§7您可直接与手机基岩版及电脑好友（输入 §a/hub§7）同图生存；若需解锁核电与机械动力主服，运行客户端 §e【一键同步服务器最新模组与配置】在线热更新.bat §7后输入 §6/ind §7即可。"));
                } else {
                    p.sendMessage(Component.text("§b[双子服互通] §a已进入全版本/手机电脑同图互通共生服！§7输入 §6/ind §7可随时返回 §e重工业核电主服§7，输入 §e/twin §7查看双服在线人数。"));
                }
            }
        }).delay(1200, TimeUnit.MILLISECONDS).schedule();

        if (firstJoin) {
            String tag = bedrock ? "§b[手机基岩版]" : (isCrossVersionJava(p) ? "§d[跨版本电脑端]" : "§a[电脑Java版]");
            String where = "crossplay".equals(curName) ? "互通共生服" : "工业核电主服";
            Component notice = Component.text(tag + " §f" + p.getUsername() + " §7已上线并进入 §e" + where + "§7！");
            for (Player other : server.getAllPlayers()) {
                if (!other.getUniqueId().equals(p.getUniqueId())) {
                    String oSrv = other.getCurrentServer().map(s -> s.getServerInfo().getName()).orElse("");
                    if (!oSrv.equals(curName)) {
                        other.sendMessage(notice);
                    }
                }
            }
        }
    }

    @Subscribe(order = PostOrder.LAST)
    public void onChat(PlayerChatEvent event) {
        String msg = event.getMessage();
        if (msg == null || msg.isBlank() || msg.startsWith("/")) return;
        Player sender = event.getPlayer();
        Optional<ServerConnection> sc = sender.getCurrentServer();
        if (sc.isEmpty()) return;
        String srcSrv = sc.get().getServerInfo().getName();
        String badge = "crossplay".equals(srcSrv) ? "§8[§b互通服§8] §f" : "§8[§6工业服§8] §f";
        Component relay = Component.text(badge + sender.getUsername() + "§7: §f" + msg);
        for (Player target : server.getAllPlayers()) {
            String tSrv = target.getCurrentServer().map(s -> s.getServerInfo().getName()).orElse("");
            if (!tSrv.isEmpty() && !tSrv.equals(srcSrv)) {
                target.sendMessage(relay);
            }
        }
    }
}
