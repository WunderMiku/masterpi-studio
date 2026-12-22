package com.masterpi.studio;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Native Android bridge for standalone MasterPi Studio APK.
 *
 * Key real-device networking guarantees:
 * - Zero location permission required
 * - Dual-interface UDP :9025 <-> :9027 LAN & Phone Hotspot discovery ("LOBOT_NET_DISCOVER")
 * - Smart socket binding (openDirectSocket):
 *     1) Wi-Fi client subnet (HW-* 192.168.149.x or home router) -> binds to Wi-Fi Network
 *     2) Phone Personal Hotspot subnet (e.g. ap0/wlan1 10.73.110.x or 192.168.43.x) -> binds
 *        socket source IP directly to the hotspot interface IPv4 so Dual-5G cellular policy routing
 *        NEVER hijacks 10.x.x.x hotspot traffic!
 * - Fresh Connection: close HTTP/1.1 client over direct TCP Socket (eliminates HttpURLConnection
 *   keep-alive EOF/hang issues against MasterPi's single-threaded Werkzeug :9030 RPC server)
 * - Native Java MJPEG -> JPEG Frame Relay over the exact same direct Socket path
 */
public class MasterPiBridge {
    private static final String DISCOVER_PAYLOAD = "LOBOT_NET_DISCOVER";
    private static final int DISCOVER_LOCAL_PORT = 9025;
    private static final int DISCOVER_REMOTE_PORT = 9027;
    private static final int WIFI_PROVISION_PORT = 9026;
    private static final int WIFI_RESET_PORT = 9028;

    private final Context context;
    private final WebView webView;
    private final ExecutorService executor = Executors.newFixedThreadPool(4);

    // Native Java MJPEG -> JPEG Frame Relay
    private volatile boolean relayRunning = false;
    private volatile String relayUrl = "";
    private volatile byte[] latestRelayFrame = null;
    private volatile long relayFrameSeq = 0;
    private volatile String relayLastError = "";
    private Thread relayThread = null;

    public MasterPiBridge(Context context, WebView webView) {
        this.context = context.getApplicationContext();
        this.webView = webView;
    }

    public byte[] getLatestRelayFrame() {
        return latestRelayFrame;
    }

    @JavascriptInterface
    public synchronized void startCameraRelay(final String urlStr) {
        if (urlStr == null || urlStr.trim().isEmpty()) {
            stopCameraRelay();
            return;
        }
        if (relayRunning && urlStr.equals(relayUrl) && relayThread != null && relayThread.isAlive()) {
            return;
        }
        stopCameraRelay();
        relayUrl = urlStr.trim();
        relayRunning = true;
        relayLastError = "";
        latestRelayFrame = null;
        relayFrameSeq = 0;
        relayThread = new Thread(() -> runRelayLoop(relayUrl), "MasterPiCamRelay");
        relayThread.setDaemon(true);
        relayThread.start();
    }

    @JavascriptInterface
    public synchronized void stopCameraRelay() {
        relayRunning = false;
        relayUrl = "";
        if (relayThread != null) {
            relayThread.interrupt();
            relayThread = null;
        }
        latestRelayFrame = null;
    }

    @JavascriptInterface
    public String getCameraRelayStatus() {
        JSONObject out = new JSONObject();
        try {
            out.put("running", relayRunning);
            out.put("url", relayUrl);
            out.put("seq", relayFrameSeq);
            out.put("hasFrame", latestRelayFrame != null && latestRelayFrame.length > 0);
            out.put("error", relayLastError);
        } catch (Throwable ignored) {
        }
        return out.toString();
    }

    public void shutdown() {
        stopCameraRelay();
        try {
            ConnectivityManager cm = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm != null) {
                cm.bindProcessToNetwork(null);
            }
        } catch (Throwable ignored) {
        }
        executor.shutdownNow();
    }

    @JavascriptInterface
    public void callAsync(final String callId, final String action, final String payloadJson) {
        executor.execute(() -> {
            String resultJson;
            try {
                JSONObject req = (payloadJson != null && !payloadJson.isEmpty())
                        ? new JSONObject(payloadJson)
                        : new JSONObject();
                if ("discoverLan".equals(action)) {
                    resultJson = discoverLan();
                } else if ("provisionWifi".equals(action)) {
                    resultJson = provisionWifi(
                            req.optString("host", "192.168.149.1"),
                            req.optString("ssid", ""),
                            req.optString("password", "")
                    );
                } else if ("resetWifi".equals(action)) {
                    resultJson = resetWifi(req.optString("host", "192.168.149.1"));
                } else if ("httpRequest".equals(action)) {
                    resultJson = httpRequest(
                            req.optString("method", "GET"),
                            req.optString("url", ""),
                            req.optString("headersJson", "{}"),
                            req.optString("body", ""),
                            req.optInt("timeoutMs", 4000)
                    );
                } else {
                    JSONObject err = new JSONObject();
                    err.put("ok", false);
                    err.put("error", "Unknown bridge action: " + action);
                    resultJson = err.toString();
                }
            } catch (Throwable t) {
                resultJson = "{\"ok\":false,\"error\":" + JSONObject.quote(String.valueOf(t.getMessage())) + "}";
            }
            final String js = "window.__masterpiResolve && window.__masterpiResolve("
                    + JSONObject.quote(callId) + ","
                    + JSONObject.quote(resultJson) + ");";
            if (webView != null) {
                webView.post(() -> {
                    try {
                        webView.evaluateJavascript(js, null);
                    } catch (Throwable ignored) {
                    }
                });
            }
        });
    }

    private Network findWifiNetwork() {
        try {
            ConnectivityManager cm = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return null;
            for (Network net : cm.getAllNetworks()) {
                NetworkCapabilities caps = cm.getNetworkCapabilities(net);
                if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) {
                    return net;
                }
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static int ipv4ToInt(byte[] addr) {
        return ((addr[0] & 0xFF) << 24)
                | ((addr[1] & 0xFF) << 16)
                | ((addr[2] & 0xFF) << 8)
                | (addr[3] & 0xFF);
    }

    private Network selectNetworkForHost(String targetHost) {
        if (targetHost == null || targetHost.isEmpty()) return null;
        try {
            Network wifi = findWifiNetwork();
            if (wifi == null) return null;
            if (targetHost.startsWith("192.168.149.")) return wifi;

            ConnectivityManager cm = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return wifi;
            LinkProperties lp = cm.getLinkProperties(wifi);
            if (lp == null) return wifi;

            InetAddress targetAddr = InetAddress.getByName(targetHost);
            if (!(targetAddr instanceof Inet4Address)) return null;
            int targetInt = ipv4ToInt(targetAddr.getAddress());

            for (LinkAddress la : lp.getLinkAddresses()) {
                InetAddress local = la.getAddress();
                if (local instanceof Inet4Address) {
                    int prefix = la.getPrefixLength();
                    int mask = prefix == 0 ? 0 : (0xFFFFFFFF << (32 - prefix));
                    int localInt = ipv4ToInt(local.getAddress());
                    if ((targetInt & mask) == (localInt & mask)) {
                        return wifi;
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    /**
     * Finds the exact local IPv4 address of the Android interface (such as ap0 / swlan0 / wlan1
     * for Phone Personal Hotspot) whose CIDR subnet contains targetHost.
     * Binding our TCP socket to this local IP ensures Dual-5G cellular routing never hijacks
     * 10.x.x.x / 192.168.x.x hotspot connections!
     */
    private InetAddress findLocalInterfaceForHost(String targetHost) {
        try {
            InetAddress targetAddr = InetAddress.getByName(targetHost);
            if (!(targetAddr instanceof Inet4Address)) return null;
            int targetInt = ipv4ToInt(targetAddr.getAddress());

            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface nif = ifaces.nextElement();
                if (!nif.isUp() || nif.isLoopback()) continue;
                String name = nif.getName() != null ? nif.getName().toLowerCase(Locale.ROOT) : "";
                // Skip cellular rmnet/ccmni interfaces so we never bind to 5G carrier NAT
                if (name.startsWith("rmnet") || name.startsWith("ccmni") || name.startsWith("tun") || name.startsWith("ppp")) {
                    continue;
                }
                for (InterfaceAddress ia : nif.getInterfaceAddresses()) {
                    InetAddress local = ia.getAddress();
                    if (local instanceof Inet4Address) {
                        int prefix = ia.getNetworkPrefixLength();
                        if (prefix <= 0 || prefix > 32) continue;
                        int mask = 0xFFFFFFFF << (32 - prefix);
                        int localInt = ipv4ToInt(local.getAddress());
                        if ((targetInt & mask) == (localInt & mask)) {
                            return local;
                        }
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    /**
     * Opens a connected TCP Socket to host:port using the exact right Android network path:
     * 1) Wi-Fi Network binding when host is in Wi-Fi client subnet (HW-* AP or home router)
     * 2) Local interface IP binding when host is in Phone Hotspot subnet (ap0/swlan0/wlan1)
     * 3) Unbound fallback if neither matched
     */
    private Socket openDirectSocket(String host, int port, int connectTimeoutMs, int readTimeoutMs) throws IOException {
        Network wifiNet = selectNetworkForHost(host);
        if (wifiNet != null) {
            Socket s = new Socket();
            try {
                wifiNet.bindSocket(s);
                s.setTcpNoDelay(true);
                s.setSoTimeout(readTimeoutMs);
                s.connect(new InetSocketAddress(host, port), connectTimeoutMs);
                return s;
            } catch (IOException e) {
                try { s.close(); } catch (Throwable ignored) {}
                // Fall through to interface-IP / unbound attempt
            }
        }

        InetAddress localIface = findLocalInterfaceForHost(host);
        if (localIface != null) {
            Socket s = new Socket();
            try {
                s.bind(new InetSocketAddress(localIface, 0));
                s.setTcpNoDelay(true);
                s.setSoTimeout(readTimeoutMs);
                s.connect(new InetSocketAddress(host, port), connectTimeoutMs);
                return s;
            } catch (IOException e) {
                try { s.close(); } catch (Throwable ignored) {}
                // Fall through to unbound attempt
            }
        }

        Socket fallback = new Socket();
        fallback.setTcpNoDelay(true);
        fallback.setSoTimeout(readTimeoutMs);
        fallback.connect(new InetSocketAddress(host, port), connectTimeoutMs);
        return fallback;
    }

    @JavascriptInterface
    public void bindRouteForHost(String host) {
        try {
            ConnectivityManager cm = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return;
            if (host == null || host.isEmpty() || "127.0.0.1".equals(host)) {
                cm.bindProcessToNetwork(null);
                return;
            }
            Network net = selectNetworkForHost(host);
            if (net != null) {
                NetworkCapabilities caps = cm.getNetworkCapabilities(net);
                boolean hasInternet = caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
                if (!hasInternet || host.startsWith("192.168.149.")) {
                    cm.bindProcessToNetwork(net);
                    return;
                }
            }
            cm.bindProcessToNetwork(null);
        } catch (Throwable ignored) {
        }
    }

    @JavascriptInterface
    public void openHotspotSettings() {
        try {
            Intent intent = new Intent(Intent.ACTION_MAIN);
            intent.setComponent(new ComponentName("com.android.settings", "com.android.settings.TetherSettings"));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            context.startActivity(intent);
        } catch (Throwable t1) {
            try {
                Intent fallback = new Intent(Settings.ACTION_WIRELESS_SETTINGS);
                fallback.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(fallback);
            } catch (Throwable t2) {
                try {
                    Intent fallback2 = new Intent(Settings.ACTION_SETTINGS);
                    fallback2.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(fallback2);
                } catch (Throwable ignored) {
                }
            }
        }
    }

    // ---- Clean HTTP/1.1 Header Reader (exact byte boundary, zero over-read) ----
    private static String readHeaderBlock(InputStream in) throws IOException {
        ByteArrayOutputStream buf = new ByteArrayOutputStream(512);
        int state = 0; // matches \r\n\r\n
        int b;
        while ((b = in.read()) != -1) {
            buf.write(b);
            if (state == 0 && b == '\r') state = 1;
            else if (state == 1 && b == '\n') state = 2;
            else if (state == 2 && b == '\r') state = 3;
            else if (state == 3 && b == '\n') break;
            else state = (b == '\r') ? 1 : 0;
            if (buf.size() > 32768) break;
        }
        return buf.toString(StandardCharsets.ISO_8859_1.name());
    }

    private static String readLineAscii(InputStream in) throws IOException {
        ByteArrayOutputStream buf = new ByteArrayOutputStream(64);
        int b;
        while ((b = in.read()) != -1) {
            if (b == '\n') break;
            if (b != '\r') buf.write(b);
        }
        return buf.toString(StandardCharsets.US_ASCII.name());
    }

    private static byte[] readChunkedBody(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream(4096);
        while (true) {
            String sizeLine = readLineAscii(in).trim();
            if (sizeLine.isEmpty()) break;
            int semi = sizeLine.indexOf(';');
            if (semi >= 0) sizeLine = sizeLine.substring(0, semi).trim();
            int chunkSize;
            try {
                chunkSize = Integer.parseInt(sizeLine, 16);
            } catch (NumberFormatException nfe) {
                break;
            }
            if (chunkSize <= 0) break;
            byte[] chunk = new byte[chunkSize];
            int off = 0;
            while (off < chunkSize) {
                int r = in.read(chunk, off, chunkSize - off);
                if (r == -1) break;
                off += r;
            }
            out.write(chunk, 0, off);
            // Consume trailing \r\n after chunk
            readLineAscii(in);
        }
        return out.toByteArray();
    }

    private static byte[] readFixedOrEof(InputStream in, int contentLength) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream(contentLength > 0 ? Math.min(contentLength, 65536) : 4096);
        byte[] buf = new byte[4096];
        if (contentLength >= 0) {
            int remaining = contentLength;
            while (remaining > 0) {
                int n = in.read(buf, 0, Math.min(buf.length, remaining));
                if (n == -1) break;
                out.write(buf, 0, n);
                remaining -= n;
            }
        } else {
            int n;
            while ((n = in.read(buf)) != -1) {
                out.write(buf, 0, n);
            }
        }
        return out.toByteArray();
    }

    private void runRelayLoop(String targetUrl) {
        while (relayRunning && targetUrl.equals(relayUrl)) {
            Socket sock = null;
            try {
                URL url = new URL(targetUrl);
                String host = url.getHost();
                int port = url.getPort() > 0 ? url.getPort() : 80;
                String pathAndQuery = url.getFile();
                if (pathAndQuery == null || pathAndQuery.isEmpty()) pathAndQuery = "/";

                sock = openDirectSocket(host, port, 3500, 6000);
                OutputStream os = sock.getOutputStream();
                String req = "GET " + pathAndQuery + " HTTP/1.1\r\n"
                        + "Host: " + host + ":" + port + "\r\n"
                        + "User-Agent: MasterPiStudio/1.0\r\n"
                        + "Accept: */*\r\n"
                        + "Connection: close\r\n\r\n";
                os.write(req.getBytes(StandardCharsets.US_ASCII));
                os.flush();

                BufferedInputStream in = new BufferedInputStream(sock.getInputStream(), 16384);
                String headerBlock = readHeaderBlock(in);
                int status = parseStatusCode(headerBlock);
                if (status < 200 || status >= 300) {
                    relayLastError = status > 0 ? ("HTTP " + status) : "无 HTTP 响应头";
                    Thread.sleep(500);
                    continue;
                }
                relayLastError = "";

                byte[] chunk = new byte[16384];
                ByteArrayOutputStream frameBuf = new ByteArrayOutputStream(65536);
                boolean inJpeg = false;
                int prev = -1;

                while (relayRunning && targetUrl.equals(relayUrl)) {
                    int n = in.read(chunk);
                    if (n == -1) break;
                    for (int i = 0; i < n; i++) {
                        int b = chunk[i] & 0xFF;
                        if (!inJpeg) {
                            if (prev == 0xFF && b == 0xD8) {
                                frameBuf.reset();
                                frameBuf.write(0xFF);
                                frameBuf.write(0xD8);
                                inJpeg = true;
                            }
                        } else {
                            frameBuf.write(b);
                            if (frameBuf.size() > 650_000) {
                                inJpeg = false;
                                frameBuf.reset();
                            } else if (prev == 0xFF && b == 0xD9) {
                                if (frameBuf.size() > 512) {
                                    latestRelayFrame = frameBuf.toByteArray();
                                    relayFrameSeq++;
                                }
                                inJpeg = false;
                                frameBuf.reset();
                            }
                        }
                        prev = b;
                    }
                }
            } catch (Throwable t) {
                if (relayRunning) {
                    relayLastError = String.valueOf(t.getMessage());
                    try {
                        Thread.sleep(450);
                    } catch (InterruptedException ie) {
                        break;
                    }
                }
            } finally {
                if (sock != null) {
                    try { sock.close(); } catch (Throwable ignored) {}
                }
            }
        }
    }

    private static int parseStatusCode(String headerBlock) {
        if (headerBlock == null || headerBlock.isEmpty()) return 0;
        int eol = headerBlock.indexOf('\n');
        String firstLine = (eol >= 0 ? headerBlock.substring(0, eol) : headerBlock).trim();
        String[] parts = firstLine.split("\\s+");
        if (parts.length >= 2) {
            try {
                return Integer.parseInt(parts[1]);
            } catch (NumberFormatException ignored) {
            }
        }
        return 0;
    }

    private Set<InetAddress> getBroadcastTargets() {
        Set<InetAddress> targets = new HashSet<>();
        try {
            targets.add(InetAddress.getByName("255.255.255.255"));
            targets.add(InetAddress.getByName("192.168.149.255"));
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface nif = ifaces.nextElement();
                if (!nif.isUp() || nif.isLoopback()) continue;
                for (InterfaceAddress ia : nif.getInterfaceAddresses()) {
                    InetAddress bcast = ia.getBroadcast();
                    if (bcast instanceof Inet4Address) {
                        targets.add(bcast);
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        return targets;
    }

    private boolean probeBridgeHealth(String ip, int bridgePort) {
        try {
            String raw = httpRequest("GET", "http://" + ip + ":" + bridgePort + "/api/health", "{}", "", 650);
            JSONObject obj = new JSONObject(raw);
            if (obj.optBoolean("ok", false)) {
                String body = obj.optString("body", "");
                return body.contains("masterpi-bridge") || body.contains("\"ok\"");
            }
        } catch (Throwable ignored) {
        }
        return false;
    }

    @JavascriptInterface
    public String getAppInfo() {
        JSONObject out = new JSONObject();
        try {
            out.put("platform", "android");
            out.put("version", "1.0.2");
            out.put("sdkInt", Build.VERSION.SDK_INT);
            out.put("model", Build.MODEL);
            JSONArray localIps = new JSONArray();
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface nif = ifaces.nextElement();
                if (!nif.isUp() || nif.isLoopback()) continue;
                for (InterfaceAddress ia : nif.getInterfaceAddresses()) {
                    if (ia.getAddress() instanceof Inet4Address) {
                        localIps.put(nif.getName() + ":" + ia.getAddress().getHostAddress());
                    }
                }
            }
            out.put("interfaces", localIps);
        } catch (Throwable ignored) {
        }
        return out.toString();
    }

    @JavascriptInterface
    public void haptic(String kind) {
        try {
            Vibrator v = (Vibrator) context.getSystemService(Context.VIBRATOR_SERVICE);
            if (v == null || !v.hasVibrator()) return;
            long ms = "heavy".equals(kind) ? 55L : "medium".equals(kind) ? 24L : 12L;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                int amp = "heavy".equals(kind) ? 230 : "medium".equals(kind) ? 140 : 70;
                v.vibrate(VibrationEffect.createOneShot(ms, amp));
            } else {
                v.vibrate(ms);
            }
        } catch (Throwable ignored) {
        }
    }

    private void runDiscoverPass(Network bindNet, Set<InetAddress> bcasts, int rounds, Map<String, JSONObject> discovered) {
        DatagramSocket sock = null;
        try {
            try {
                sock = new DatagramSocket(null);
                sock.setReuseAddress(true);
                sock.setBroadcast(true);
                sock.bind(new InetSocketAddress(DISCOVER_LOCAL_PORT));
            } catch (Throwable bindErr) {
                if (sock != null) sock.close();
                sock = new DatagramSocket();
                sock.setReuseAddress(true);
                sock.setBroadcast(true);
            }

            if (bindNet != null) {
                try {
                    bindNet.bindSocket(sock);
                } catch (Throwable ignored) {
                }
            }
            sock.setSoTimeout(260);
            byte[] payload = DISCOVER_PAYLOAD.getBytes(StandardCharsets.US_ASCII);

            for (int round = 0; round < rounds; round++) {
                for (InetAddress target : bcasts) {
                    try {
                        DatagramPacket pkt = new DatagramPacket(payload, payload.length, target, DISCOVER_REMOTE_PORT);
                        sock.send(pkt);
                    } catch (Throwable ignored) {
                    }
                }
                long deadline = System.currentTimeMillis() + 300;
                while (System.currentTimeMillis() < deadline) {
                    byte[] recvBuf = new byte[128];
                    DatagramPacket resp = new DatagramPacket(recvBuf, recvBuf.length);
                    try {
                        sock.receive(resp);
                        String ip = resp.getAddress().getHostAddress();
                        String raw = new String(resp.getData(), 0, resp.getLength(), StandardCharsets.US_ASCII).trim();
                        int lastColon = raw.lastIndexOf(':');
                        if (lastColon <= 0) continue;
                        String model = raw.substring(0, lastColon).trim();
                        String tail = raw.substring(lastColon + 1).trim();
                        if (tail.length() > 8) tail = tail.substring(0, 8);
                        String deviceId = model + ":" + tail;
                        if (!deviceId.toUpperCase().contains("MASTERPI")) continue;

                        if (!discovered.containsKey(ip)) {
                            JSONObject dev = new JSONObject();
                            dev.put("ip", ip);
                            dev.put("device_id", deviceId);
                            dev.put("model", model.replace("_1.0", "").replace("_2.0", "").replace("_3.0", ""));
                            dev.put("hw_rev", deviceId.contains("1.0") ? "v1.0" : "v2");
                            dev.put("bridge_available", probeBridgeHealth(ip, 9040));
                            discovered.put(ip, dev);
                        }
                    } catch (SocketTimeoutException ste) {
                        break;
                    }
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (sock != null) sock.close();
        }
    }

    @JavascriptInterface
    public String discoverLan() {
        JSONObject result = new JSONObject();
        JSONArray devicesArr = new JSONArray();
        WifiManager.MulticastLock mlock = null;
        try {
            WifiManager wm = (WifiManager) context.getSystemService(Context.WIFI_SERVICE);
            if (wm != null) {
                mlock = wm.createMulticastLock("MasterPiDiscover");
                mlock.setReferenceCounted(true);
                mlock.acquire();
            }

            Set<InetAddress> bcasts = getBroadcastTargets();
            Map<String, JSONObject> discovered = new HashMap<>();

            // Pass 1: Unbound socket — scans Phone Personal Hotspot interfaces (ap0/swlan0) & default LAN
            runDiscoverPass(null, bcasts, 3, discovered);

            // Pass 2: Explicitly Wi-Fi-bound socket — reaches offline HW-* AP even when 5G cellular is ON
            Network wifi = findWifiNetwork();
            if (wifi != null) {
                runDiscoverPass(wifi, bcasts, 3, discovered);
            }

            for (JSONObject dev : discovered.values()) {
                devicesArr.put(dev);
            }
            result.put("ok", true);
            result.put("devices", devicesArr);
        } catch (Throwable t) {
            try {
                result.put("ok", false);
                result.put("error", String.valueOf(t.getMessage()));
                result.put("devices", devicesArr);
            } catch (Throwable ignored) {
            }
        } finally {
            if (mlock != null && mlock.isHeld()) {
                try {
                    mlock.release();
                } catch (Throwable ignored) {
                }
            }
        }
        return result.toString();
    }

    @JavascriptInterface
    public String provisionWifi(String host, String ssid, String password) {
        JSONObject out = new JSONObject();
        Socket sock = null;
        try {
            JSONObject inner = new JSONObject();
            inner.put("ssid", ssid);
            inner.put("passwd", password);
            JSONObject root = new JSONObject();
            root.put("setwifi", inner);

            sock = openDirectSocket(host, WIFI_PROVISION_PORT, 3500, 3500);
            OutputStream os = sock.getOutputStream();
            os.write(root.toString().getBytes(StandardCharsets.UTF_8));
            os.flush();
            out.put("ok", true);
            out.put("message", "已将「" + ssid + "」配网指令发送至 " + host + ":9026，请开启热点等待约 15–25 秒");
        } catch (Throwable t) {
            try {
                out.put("ok", false);
                out.put("error", String.valueOf(t.getMessage()));
            } catch (Throwable ignored) {
            }
        } finally {
            if (sock != null) {
                try { sock.close(); } catch (Throwable ignored) {}
            }
        }
        return out.toString();
    }

    @JavascriptInterface
    public String resetWifi(String host) {
        JSONObject out = new JSONObject();
        Socket sock = null;
        try {
            sock = openDirectSocket(host, WIFI_RESET_PORT, 3500, 3500);
            OutputStream os = sock.getOutputStream();
            os.write("resetwifi".getBytes(StandardCharsets.UTF_8));
            os.flush();
            out.put("ok", true);
            out.put("message", "已发送 resetwifi 至 " + host + ":9028，机器人将恢复 HW-* 热点");
        } catch (Throwable t) {
            try {
                out.put("ok", false);
                out.put("error", String.valueOf(t.getMessage()));
            } catch (Throwable ignored) {
            }
        } finally {
            if (sock != null) {
                try { sock.close(); } catch (Throwable ignored) {}
            }
        }
        return out.toString();
    }

    /**
     * Direct fresh-socket HTTP/1.1 client with Connection: close and exact interface binding
     * (Wi-Fi Network for HW-* AP, or hotspot local interface IP for Phone Personal Hotspot).
     * Eliminates HttpURLConnection Keep-Alive EOF/hang bugs and Dual-5G routing hijacks!
     */
    @JavascriptInterface
    public String httpRequest(String method, String urlStr, String headersJson, String body, int timeoutMs) {
        JSONObject out = new JSONObject();
        Socket sock = null;
        long t0 = System.currentTimeMillis();
        try {
            URL url = new URL(urlStr);
            String host = url.getHost();
            int port = url.getPort() > 0 ? url.getPort() : ("https".equalsIgnoreCase(url.getProtocol()) ? 443 : 80);
            String pathAndQuery = url.getFile();
            if (pathAndQuery == null || pathAndQuery.isEmpty()) pathAndQuery = "/";

            int to = timeoutMs > 0 ? timeoutMs : 4500;
            sock = openDirectSocket(host, port, to, to);

            byte[] bodyBytes = (body != null && !body.isEmpty() && !"GET".equalsIgnoreCase(method) && !"HEAD".equalsIgnoreCase(method))
                    ? body.getBytes(StandardCharsets.UTF_8)
                    : null;

            StringBuilder req = new StringBuilder(256);
            req.append(method.toUpperCase(Locale.ROOT)).append(' ').append(pathAndQuery).append(" HTTP/1.1\r\n");
            req.append("Host: ").append(host).append(':').append(port).append("\r\n");
            req.append("Connection: close\r\n");

            boolean hasContentType = false;
            if (headersJson != null && !headersJson.isEmpty()) {
                JSONObject hdrs = new JSONObject(headersJson);
                Iterator<String> keys = hdrs.keys();
                while (keys.hasNext()) {
                    String k = keys.next();
                    if ("connection".equalsIgnoreCase(k) || "host".equalsIgnoreCase(k) || "content-length".equalsIgnoreCase(k)) {
                        continue;
                    }
                    if ("content-type".equalsIgnoreCase(k)) hasContentType = true;
                    req.append(k).append(": ").append(hdrs.optString(k, "")).append("\r\n");
                }
            }
            if (bodyBytes != null) {
                if (!hasContentType) {
                    req.append("Content-Type: application/json; charset=utf-8\r\n");
                }
                req.append("Content-Length: ").append(bodyBytes.length).append("\r\n");
            }
            req.append("\r\n");

            OutputStream os = sock.getOutputStream();
            os.write(req.toString().getBytes(StandardCharsets.US_ASCII));
            if (bodyBytes != null) {
                os.write(bodyBytes);
            }
            os.flush();

            BufferedInputStream in = new BufferedInputStream(sock.getInputStream(), 8192);
            String headerBlock = readHeaderBlock(in);
            int status = parseStatusCode(headerBlock);

            boolean isChunked = false;
            int contentLength = -1;
            for (String line : headerBlock.split("\r?\n")) {
                int colon = line.indexOf(':');
                if (colon <= 0) continue;
                String hk = line.substring(0, colon).trim().toLowerCase(Locale.ROOT);
                String hv = line.substring(colon + 1).trim();
                if ("transfer-encoding".equals(hk) && hv.toLowerCase(Locale.ROOT).contains("chunked")) {
                    isChunked = true;
                } else if ("content-length".equals(hk)) {
                    try {
                        contentLength = Integer.parseInt(hv);
                    } catch (NumberFormatException ignored) {
                    }
                }
            }

            byte[] respBytes = isChunked ? readChunkedBody(in) : readFixedOrEof(in, contentLength);
            String respText = new String(respBytes, StandardCharsets.UTF_8);

            out.put("ok", status >= 200 && status < 300);
            out.put("status", status);
            out.put("body", respText);
            out.put("latencyMs", System.currentTimeMillis() - t0);
        } catch (Throwable t) {
            try {
                out.put("ok", false);
                out.put("status", 0);
                out.put("error", t.getClass().getSimpleName() + ": " + String.valueOf(t.getMessage()));
                out.put("latencyMs", System.currentTimeMillis() - t0);
            } catch (Throwable ignored) {
            }
        } finally {
            if (sock != null) {
                try { sock.close(); } catch (Throwable ignored) {}
            }
        }
        return out.toString();
    }
}
