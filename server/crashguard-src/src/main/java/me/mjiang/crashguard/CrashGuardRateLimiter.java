package me.mjiang.crashguard;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

public final class CrashGuardRateLimiter {
    public static final Logger LOGGER = LoggerFactory.getLogger("McEdgeCrashGuard");
    private static final Map<String, Long> LAST_LOG_MS = new ConcurrentHashMap<>();

    private CrashGuardRateLimiter() {}

    public static boolean shouldLog(String key, long windowMs) {
        long now = System.currentTimeMillis();
        Long prev = LAST_LOG_MS.get(key);
        if (prev == null || (now - prev) >= windowMs) {
            LAST_LOG_MS.put(key, now);
            return true;
        }
        return false;
    }
}
