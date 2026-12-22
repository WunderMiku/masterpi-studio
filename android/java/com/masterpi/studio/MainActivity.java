package com.masterpi.studio;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

/**
 * Standalone portrait Android Activity hosting MasterPi Studio Mobile UI
 * served cleanly from bundled assets via http://appassets.masterpi.local/.
 *
 * Uses http:// (not https://) so Chromium WebView never blocks or auto-upgrades
 * plaintext LAN MJPEG video (http://<ip>:8080/?action=stream) or WebSocket (ws://<ip>:9040/ws)
 * as Mixed Content / Private Network Access violations.
 */
public class MainActivity extends Activity {
    private static final String ASSET_HOST = "appassets.masterpi.local";
    private WebView webView;
    private MasterPiBridge bridge;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        Window win = getWindow();
        win.setStatusBarColor(Color.WHITE);
        win.setNavigationBarColor(Color.WHITE);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            int flags = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            }
            win.getDecorView().setSystemUiVisibility(flags);
        }

        // Root container with safe system bar / cutout / IME inset padding for Android 7-15 (edge-to-edge safe)
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.WHITE);
        root.setLayoutParams(new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
        ));
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                Insets bars = insets.getInsets(
                        WindowInsets.Type.systemBars()
                                | WindowInsets.Type.displayCutout()
                                | WindowInsets.Type.ime()
                );
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsets.CONSUMED;
            } else {
                v.setPadding(
                        insets.getSystemWindowInsetLeft(),
                        insets.getSystemWindowInsetTop(),
                        insets.getSystemWindowInsetRight(),
                        insets.getSystemWindowInsetBottom()
                );
                return insets.consumeSystemWindowInsets();
            }
        });

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#F8F9FA"));
        webView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        webView.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
        ));

        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        ws.setAllowFileAccess(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        ws.setCacheMode(WebSettings.LOAD_NO_CACHE);
        ws.setUseWideViewPort(true);
        ws.setLoadWithOverviewMode(true);

        bridge = new MasterPiBridge(this, webView);
        webView.addJavascriptInterface(bridge, "MasterPiAndroid");
        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (uri != null && ASSET_HOST.equalsIgnoreCase(uri.getHost())) {
                    String path = uri.getPath();
                    if (path == null || path.isEmpty() || "/".equals(path)) {
                        path = "/index.html";
                    }

                    // Native Java JPEG Frame Relay endpoint (bypasses any WebView MJPEG/boundary/routing quirk)
                    if ("/__cam__/frame".equals(path)) {
                        byte[] jpeg = bridge != null ? bridge.getLatestRelayFrame() : null;
                        Map<String, String> headers = new HashMap<>();
                        headers.put("Cache-Control", "no-store, no-cache, must-revalidate");
                        if (jpeg != null && jpeg.length > 0) {
                            return new WebResourceResponse(
                                    "image/jpeg",
                                    null,
                                    200,
                                    "OK",
                                    headers,
                                    new ByteArrayInputStream(jpeg)
                            );
                        }
                        return new WebResourceResponse(
                                "text/plain",
                                "UTF-8",
                                503,
                                "Waiting for frame",
                                headers,
                                new ByteArrayInputStream("no frame yet".getBytes(StandardCharsets.UTF_8))
                        );
                    }

                    String assetPath = "www" + path;
                    try {
                        InputStream is = getAssets().open(assetPath);
                        Map<String, String> headers = new HashMap<>();
                        headers.put("Cache-Control", "no-cache");
                        return new WebResourceResponse(guessMime(assetPath), "UTF-8", 200, "OK", headers, is);
                    } catch (Throwable ignored) {
                        // SPA fallback to index.html for non-file paths
                        if (!path.contains(".")) {
                            try {
                                InputStream is = getAssets().open("www/index.html");
                                return new WebResourceResponse("text/html", "UTF-8", is);
                            } catch (Throwable ignored2) {
                            }
                        }
                    }
                }
                return super.shouldInterceptRequest(view, request);
            }
        });

        root.addView(webView);
        setContentView(root);
        root.requestApplyInsets();
        // Plain http:// local origin ensures zero Mixed Content / Private Network Access blocking
        // when loading http://<robotIp>:8080/?action=stream or ws://<robotIp>:9040/ws.
        webView.loadUrl("http://" + ASSET_HOST + "/index.html");
    }

    private static String guessMime(String path) {
        String lower = path.toLowerCase();
        if (lower.endsWith(".html")) return "text/html";
        if (lower.endsWith(".js") || lower.endsWith(".mjs")) return "application/javascript";
        if (lower.endsWith(".css")) return "text/css";
        if (lower.endsWith(".svg")) return "image/svg+xml";
        if (lower.endsWith(".png")) return "image/png";
        if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
        if (lower.endsWith(".json")) return "application/json";
        if (lower.endsWith(".woff2")) return "font/woff2";
        return "application/octet-stream";
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (bridge != null) {
            bridge.shutdown();
            bridge = null;
        }
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }
}
