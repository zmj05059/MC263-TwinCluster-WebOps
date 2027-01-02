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
import net.kyori.adventure.text.event.ClickEvent;
import net.kyori.adventure.text.event.HoverEvent;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.text.serializer.plain.PlainTextComponentSerializer;
import org.slf4j.Logger;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;

/**
 * MC Edge Twin-Server Smart Compatibility & Modded PLAY Passthrough Router (v2027.01.02)
 *
 * Production Upgrades in v2027.01.02:
 * 1. Modded Brigadier Command Tree & Sound/Effect Raw Passthrough across all modern protocols.
 * 2. Strict Bedrock Isolation: Bedrock players (.prefix / Geyser / Floodgate) always route to
 *    crossplay and NEVER bounce onto industrial during kicks/restarts.
 * 3. Restart vs Missing-Mod Disambiguation + Auto-Recovery Ping: Distinguishes backend restart
 *    ("Connection refused") from incomplete/third-party missing-registry kicks, remembering
 *    modded players and automatically notifying them with a clickable [/ind] button as soon as
 *    industrial finishes booting so players never get stranded in crossplay!
 */
public final class McEdgeTwinRouter {
    private static final int PROTOCOL_MC_26_3 = ProtocolVersion.MINECRAFT_26_3.getProtocol();

    private final ProxyServer server;
    private final Logger logger;
    private final Map<UUID, String> clientBrands = new ConcurrentHashMap<>();
    private final Map<UUID, String> compatModeReasons = new ConcurrentHashMap<>();
    private final Set<UUID> knownModdedPlayers = ConcurrentHashMap.newKeySet();

    @Inject
    public McEdgeTwinRouter(ProxyServer server, Logger logger) {
        this.server = server;
        this.logger = logger;
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    private void enableModdedPlayPacketRawPassthrough() {
        String[] passthroughClasses = new String[]{
                "com.velocitypowered.proxy.protocol.packet.AvailableCommandsPacket",
                "com.velocitypowered.proxy.protocol.packet.ClientboundSoundEntityPacket",
                "com.velocitypowered.proxy.protocol.packet.ClientboundStopSoundPacket",
                "com.velocitypowered.proxy.protocol.packet.ClientboundPostEffectsPacket"
        };
        try {
            Class<?> srClass = Class.forName("com.velocitypowered.proxy.protocol.StateRegistry");
            Object playState = Enum.valueOf((Class<Enum>) srClass, "PLAY");
            Class<?> dirClass = Class.forName("com.velocitypowered.proxy.protocol.ProtocolUtils$Direction");
            Object clientboundDir = Enum.valueOf((Class<Enum>) dirClass, "CLIENTBOUND");
            Method getProtoReg = srClass.getMethod("getProtocolRegistry", dirClass, ProtocolVersion.class);

            Field classToIdField = null;
            Field idToSupplierField = null;
            int totalRemoved = 0;

            for (ProtocolVersion pv : ProtocolVersion.values()) {
                if (pv.isLegacy() || pv.isUnknown()) {
                    continue;
                }
                Object protoReg = getProtoReg.invoke(playState, clientboundDir, pv);
                if (protoReg == null) {
                    continue;
                }
                if (classToIdField == null) {
                    classToIdField = protoReg.getClass().getDeclaredField("packetClassToId");
                    classToIdField.setAccessible(true);
                    idToSupplierField = protoReg.getClass().getDeclaredField("packetIdToSupplier");
                    idToSupplierField.setAccessible(true);
                }
                Map<Class<?>, Integer> classToId = (Map<Class<?>, Integer>) classToIdField.get(protoReg);
                Object idToSupplier = idToSupplierField.get(protoReg);
                Method removeByInt = idToSupplier.getClass().getMethod("remove", int.class);

                for (String cn : passthroughClasses) {
                    try {
                        Class<?> pktCls = Class.forName(cn);
                        Integer pid = classToId.get(pktCls);
                        if (pid != null && pid >= 0) {
                            Object old = removeByInt.invoke(idToSupplier, pid.intValue());
                            if (old != null) {
                                totalRemoved++;
                            }
                        }
                    } catch (ClassNotFoundException ignored) {
                    }
                }
            }
            logger.info("[McEdgeTwinRouter v2027.01.02] Enabled zero-copy modded PLAY packet passthrough ({} protocol mappings bypassed).", totalRemoved);
        } catch (Throwable t) {
            logger.error("[McEdgeTwinRouter] Failed to configure modded PLAY passthrough", t);
        }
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

    private boolean isBackendUnavailableReason(String lowerReason) {
        return lowerReason.contains("connection refused")
                || lowerReason.contains("unable to connect")
                || lowerReason.contains("annotatedconnectexception")
                || lowerReason.contains("connecttimeout")
                || lowerReason.contains("timed out")
                || lowerReason.contains("closedchannel")
                || lowerReason.contains("restarting")
                || lowerReason.contains("shutting down")
                || lowerReason.contains("server closed");
    }

    @Subscribe
    public void onClientBrand(PlayerClientBrandEvent event) {
        String brand = event.getBrand();
        if (brand != null) {
            UUID uid = event.getPlayer().getUniqueId();
            clientBrands.put(uid, brand);
            String bl = brand.trim().toLowerCase();
            if (bl.contains("fabric") || bl.contains("quilt") || bl.contains("forge")) {
                knownModdedPlayers.add(uid);
            }
        }
    }

    @Subscribe
    public void onProxyInit(ProxyInitializeEvent event) {
        enableModdedPlayPacketRawPassthrough();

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
            compatModeReasons.remove(player.getUniqueId());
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
                player.sendMessage(Component.text("[双子服智能兼容] 您当前使用跨版本客户端 (" + ver + ")，可在当前【互通共生服】无障碍同图游玩！若需进入 26.3 重工业核电主服，请使用 26.3 整合包。", NamedTextColor.GOLD));
                return;
            }
            if (isPureVanillaBrand(player) && !knownModdedPlayers.contains(player.getUniqueId())) {
                player.sendMessage(Component.text("[双子服智能兼容] 检测到您当前为纯原版 (Vanilla) 无模组客户端，可在当前【互通共生服】无障碍同图联机！若需进入重工业核电主服，请使用 Fabric 模组整合包启动。", NamedTextColor.GOLD));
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
            compatModeReasons.remove(player.getUniqueId());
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
        if (isPureVanillaBrand(p) && !knownModdedPlayers.contains(p.getUniqueId()) && cross.isPresent()) {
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

    private void scheduleIndustrialRecoveryNotice(Player p, RegisteredServer indSrv) {
        server.getScheduler().buildTask(this, () -> {
            if (!p.isActive()) return;
            boolean inCross = p.getCurrentServer()
                    .map(s -> "crossplay".equals(s.getServerInfo().getName()))
                    .orElse(false);
            if (!inCross) return;
            indSrv.ping().whenComplete((pong, err) -> {
                if (err == null && pong != null && p.isActive()) {
                    boolean stillInCross = p.getCurrentServer()
                            .map(s -> "crossplay".equals(s.getServerInfo().getName()))
                            .orElse(false);
                    if (stillInCross) {
                        Component clickBtn = Component.text(" [点击立即返回工业主服 /ind] ", NamedTextColor.GREEN)
                                .clickEvent(ClickEvent.runCommand("/ind"))
                                .hoverEvent(HoverEvent.showText(Component.text("点击切换回重工业核电主服 (industrial)")));
                        p.sendMessage(Component.text("§a[双子服高可用守护] §6重工业核电主服已启动就绪！", NamedTextColor.GOLD).append(clickBtn));
                    }
                }
            });
        }).delay(14, TimeUnit.SECONDS).schedule();
    }

    @Subscribe(order = PostOrder.FIRST)
    public void onKicked(KickedFromServerEvent event) {
        Player p = event.getPlayer();
        String fromName = event.getServer().getServerInfo().getName();
        String reasonPlain = event.getServerKickReason()
                .map(c -> PlainTextComponentSerializer.plainText().serialize(c))
                .orElse("");
        String lower = reasonPlain.toLowerCase();

        // Never allow Bedrock players kicked from crossplay to bounce onto modded industrial!
        if (isBedrockPlayer(p)) {
            if ("crossplay".equals(fromName)) {
                Component msg = event.getServerKickReason().orElse(Component.text("互通共生服正在保存或重启，请稍后重连。", NamedTextColor.YELLOW));
                event.setResult(KickedFromServerEvent.DisconnectPlayer.create(msg));
            }
            return;
        }

        if (!"industrial".equals(fromName)) {
            return;
        }
        if (lower.contains("ban") || lower.contains("封禁") || lower.contains("whitelist") || lower.contains("白名单")) {
            return;
        }

        Optional<RegisteredServer> cross = server.getServer("crossplay");
        if (cross.isEmpty()) {
            return;
        }

        boolean backendDown = isBackendUnavailableReason(lower);

        // Only redirect during server connect handshake, OR if industrial itself just shut down / restarted mid-game
        if (!event.kickedDuringServerConnect() && !backendDown && !lower.contains("server closed") && !lower.contains("shutting down")) {
            return;
        }

        logger.info("[McEdgeTwinRouter] Player {} industrial connect/session fallback (down={}, duringConnect={}, reason={}) -> crossplay.",
                p.getUsername(), backendDown, event.kickedDuringServerConnect(), reasonPlain.replace("\n", " "));

        boolean alreadyInCrossplay = p.getCurrentServer()
                .map(s -> "crossplay".equals(s.getServerInfo().getName()))
                .orElse(false);

        if (alreadyInCrossplay) {
            if (backendDown) {
                event.setResult(KickedFromServerEvent.Notify.create(Component.text(
                        "§e[双子服高可用守护] §6重工业核电主服正在启动加载中（预计 10~15 秒），已为您保持在当前【互通共生服】不断线！"
                )));
                server.getServer("industrial").ifPresent(ind -> scheduleIndustrialRecoveryNotice(p, ind));
            } else {
                event.setResult(KickedFromServerEvent.Notify.create(Component.text(
                        "§e[双子服残缺/第三方客户端容错] §c当前客户端缺少部分核心工业注册表模组，无法直接切入重工业主服。§a已安全保留在【互通共生服】继续游玩！§7运行整合包目录 §b【一键同步服务器最新模组与配置】在线热更新.bat §7即可补齐。"
                )));
            }
            return;
        }

        if (backendDown) {
            compatModeReasons.put(p.getUniqueId(), "工业主服热重启临时避险等候");
            event.setResult(KickedFromServerEvent.RedirectPlayer.create(
                    cross.get(),
                    Component.text("§e[双子服高可用守护] §6重工业核电主服正在热重启自愈中，已临时接入【互通共生服】不断线等候（就绪后将提示您点 /ind 一键返回）！", NamedTextColor.GOLD)
            ));
            server.getServer("industrial").ifPresent(ind -> scheduleIndustrialRecoveryNotice(p, ind));
        } else {
            compatModeReasons.put(p.getUniqueId(), "残缺/第三方客户端智能兼容降级");
            event.setResult(KickedFromServerEvent.RedirectPlayer.create(
                    cross.get(),
                    Component.text("§b[双子服智能容错] §e检测到客户端缺少部分核心工业注册表模组，已无感为您接入【全版本/零模组互通共生服】继续游玩！", NamedTextColor.AQUA)
            ));
        }
    }

    @Subscribe
    public void onPostConnect(ServerPostConnectEvent event) {
        Player p = event.getPlayer();
        boolean firstJoin = (event.getPreviousServer() == null);
        String targetAtEvent = p.getCurrentServer().map(s -> s.getServerInfo().getName()).orElse("");
        boolean bedrock = isBedrockPlayer(p);

        if ("industrial".equals(targetAtEvent) && !bedrock) {
            knownModdedPlayers.add(p.getUniqueId());
        }

        server.getScheduler().buildTask(this, () -> {
            if (!p.isActive()) return;
            String curName = p.getCurrentServer().map(s -> s.getServerInfo().getName()).orElse("");
            if (!curName.equals(targetAtEvent)) return;

            String compatReason = compatModeReasons.remove(p.getUniqueId());
            if ("industrial".equals(curName)) {
                p.sendMessage(Component.text("§b[双子服互通] §a已进入 §6重工业核电主服 (industrial)§a！§7输入 §e/hub §7可前往互通共生服与手机/原版好友同图游玩，输入 §e/skin set §7可自定义皮肤。"));
            } else if ("crossplay".equals(curName)) {
                if (bedrock) {
                    p.sendMessage(Component.text("§b[基岩互通服] §a欢迎手机/平板端进服！§7可用 §e/spawn §7主城、§e/sethome §7设家、§e/tpa §7互传、金锄头圈地；让电脑好友输入 §a/hub §7即可同图游玩！"));
                } else if ("工业主服热重启临时避险等候".equals(compatReason)) {
                    p.sendMessage(Component.text("§e[双子服高可用守护] §a当前暂在【互通共生服】避险等候；重工业主服加载完毕后将自动提醒，随时输入 §6/ind §a即可返回工业世界！"));
                } else if (compatReason != null) {
                    p.sendMessage(Component.text("§b[双子服智能兼容] §a已通过【" + compatReason + "】进入互通共生服！§7可直接与手机及电脑好友同图生存；若需进入多玩法科技工业主服，运行整合包内 §e【一键同步服务器最新模组与配置】在线热更新.bat §7后输入 §6/ind §7即可。"));
                } else {
                    p.sendMessage(Component.text("§b[双子服互通] §a已进入手机/电脑同图互通共生服 (crossplay)！§7输入 §6/ind §7可随时返回重工业核电主服，输入 §e/twin §7查看双服在线人数。"));
                }
            }
        }).delay(1000, TimeUnit.MILLISECONDS).schedule();

        if (firstJoin) {
            String tag = bedrock ? "§b[手机基岩版]" : (isCrossVersionJava(p) ? "§d[跨版本电脑端]" : "§a[电脑Java版]");
            String where = "crossplay".equals(targetAtEvent) ? "互通共生服" : "重工业核电主服";
            Component notice = Component.text(tag + " §f" + p.getUsername() + " §7已上线并进入 §e" + where + "§7！");
            for (Player other : server.getAllPlayers()) {
                if (!other.getUniqueId().equals(p.getUniqueId())) {
                    String oSrv = other.getCurrentServer().map(s -> s.getServerInfo().getName()).orElse("");
                    if (!oSrv.equals(targetAtEvent)) {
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
