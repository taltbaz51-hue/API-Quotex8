package com.shibl.trading;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;

import java.util.ArrayDeque;
import java.util.HashSet;
import java.util.Set;

public class MainActivity extends Activity {
    private FrameLayout root;
    private WebView shiblView;
    private WebView quotexView;
    private FrameLayout quotexPanel;
    private boolean quotexLoaded = false;
    private boolean quotexWanted = false;

    private static final String SHIBL_HOME = "file:///android_asset/index.html";
    private static final String QUOTEX_HOME = "https://quotex.com/";

    // ---- Capture tool: records the first network frames of the user's OWN Quotex session on this phone.
    // Sensitive fields are masked; nothing leaves the phone until the user copies the log and sends it.
    private static final int CAP_MAX = 300;
    private final ArrayDeque<String> capLog = new ArrayDeque<>();
    private static final String CAP_JS =
        "(function(){if(window.__shiblCap||!window.ShiblCap)return;window.__shiblCap=1;var W=window.WebSocket;"
      + "function dump(v){try{if(typeof v==='string')return v;if(v instanceof ArrayBuffer){var u=new Uint8Array(v.slice(0,200));var s='';"
      + "for(var i=0;i<u.length;i++){var c=u[i];s+=(c>=32&&c<127)?String.fromCharCode(c):'.';}return '[bin '+v.byteLength+'] '+s;}"
      + "if(v&&v.size!==undefined)return '[blob '+v.size+']';return String(v);}catch(e){return '[?]';}}"
      + "window.WebSocket=function(url,p){var ws=p!==undefined?new W(url,p):new W(url);"
      + "try{ShiblCap.log('OPEN',String(url).split('?')[0]);}catch(e){}"
      + "ws.addEventListener('message',function(ev){try{ShiblCap.log('IN',dump(ev.data));}catch(e){}});"
      + "var snd=ws.send;ws.send=function(d){try{ShiblCap.log('OUT',dump(d));}catch(e){}return snd.apply(ws,arguments);};return ws;};"
      + "window.WebSocket.prototype=W.prototype;['CONNECTING','OPEN','CLOSING','CLOSED'].forEach(function(k){window.WebSocket[k]=W[k];});})();";

    /** Exposed to the Quotex page only: it can append to the masked log and nothing else. */
    private class CaptureBridge {
        @JavascriptInterface
        public void log(String dir, String data) {
            if (data == null) return;
            String d = data.length() > 600 ? data.substring(0, 600) + "..." : data;
            d = d.replaceAll("(?i)(\"?(token|ssid|session|password|pass|email|cookie|auth|authorization|key)\"?\\s*[:=]\\s*)\"[^\"]*\"", "$1\"***\"");
            synchronized (capLog) {
                capLog.addLast(System.currentTimeMillis() + " " + dir + " " + d);
                while (capLog.size() > CAP_MAX) capLog.removeFirst();
            }
        }
    }

    /** Exposed to the bundled SHIBL page only (file:///android_asset): places the Quotex window inside its box. */
    private class HostBridge {
        @JavascriptInterface
        public void show() { runOnUiThread(() -> showQuotex()); }

        @JavascriptInterface
        public void hide() { runOnUiThread(() -> hideQuotex()); }

        @JavascriptInterface
        public void place(final double x, final double y, final double w, final double h, final boolean visible) {
            runOnUiThread(() -> placeQuotex(x, y, w, h, visible));
        }

        @JavascriptInterface
        public void copyCapture() { runOnUiThread(() -> copyCaptureLog()); }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().setFlags(
            WindowManager.LayoutParams.FLAG_FULLSCREEN,
            WindowManager.LayoutParams.FLAG_FULLSCREEN
        );

        root = new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(10, 10, 10));
        shiblView = new WebView(this);

        WebSettings settings = shiblView.getSettings();
        settings.setUserAgentString(settings.getUserAgentString() + " SHIBL_ANDROID");
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setLoadsImagesAutomatically(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        // The SHIBL page is a local file and must be able to call the Termux/Render server.
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);

        shiblView.addJavascriptInterface(new HostBridge(), "ShiblHost");

        shiblView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return handleShiblNavigation(request.getUrl().toString());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return handleShiblNavigation(url);
            }
        });

        shiblView.setWebChromeClient(new WebChromeClient());
        shiblView.setOverScrollMode(View.OVER_SCROLL_NEVER);

        root.addView(shiblView, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.MATCH_PARENT
        ));

        setContentView(root);
        shiblView.loadUrl(SHIBL_HOME);
    }

    private boolean handleShiblNavigation(String url) {
        Uri uri = Uri.parse(url);

        if ("shibl".equals(uri.getScheme()) && "quotex".equals(uri.getHost())) {
            String path = uri.getPath();
            if ("/open".equals(path)) {
                showQuotex();
            } else if ("/close".equals(path)) {
                hideQuotex();
            }
            return true;
        }

        return !url.startsWith("file:///android_asset/");
    }

    /** Builds the Quotex view once. Nothing is created or loaded until the user connects to the server. */
    private void buildQuotex() {
        quotexPanel = new FrameLayout(this);
        quotexPanel.setBackgroundColor(Color.rgb(10, 10, 10));
        quotexPanel.setVisibility(View.INVISIBLE);

        quotexView = new WebView(this);
        quotexView.setBackgroundColor(Color.rgb(10, 10, 10));
        quotexView.addJavascriptInterface(new CaptureBridge(), "ShiblCap");
        try {
            if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
                Set<String> origins = new HashSet<>();
                origins.add("https://*.quotex.com");
                origins.add("https://quotex.com");
                WebViewCompat.addDocumentStartJavaScript(quotexView, CAP_JS, origins);
            }
        } catch (Throwable ignored) { }

        WebSettings settings = quotexView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setLoadsImagesAutomatically(true);
        settings.setSupportMultipleWindows(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);

        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setAcceptThirdPartyCookies(quotexView, true);

        quotexView.setWebChromeClient(new WebChromeClient());
        quotexView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                super.onPageStarted(view, url, favicon);
                view.evaluateJavascript(CAP_JS, null);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String host = request.getUrl().getHost();
                if (host == null) return true;
                return !(host.equals("quotex.com") || host.endsWith(".quotex.com"));
            }
        });

        quotexPanel.addView(quotexView, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        // Sits on top of the SHIBL page; the page tells us where its platform box is (placeQuotex).
        root.addView(quotexPanel, new FrameLayout.LayoutParams(1, 1));
    }

    private void showQuotex() {
        if (quotexPanel == null) buildQuotex();
        quotexWanted = true;
        if (quotexView != null) quotexView.onResume();
        // Load once. Hiding and re-showing keeps the page and the login session alive.
        if (!quotexLoaded && quotexView != null) {
            quotexLoaded = true;
            quotexView.loadUrl(QUOTEX_HOME);
        }
    }

    /** Hides the window without destroying it, so the Quotex login is not lost. */
    private void hideQuotex() {
        quotexWanted = false;
        if (quotexPanel != null) {
            quotexPanel.setVisibility(View.INVISIBLE);
            CookieManager.getInstance().flush();
        }
    }

    /** Moves the Quotex window onto the SHIBL page's platform box. Coordinates are CSS px of the page. */
    private void placeQuotex(double x, double y, double w, double h, boolean visible) {
        if (quotexPanel == null) return;
        if (!quotexWanted || !visible || w < 40 || h < 40) {
            quotexPanel.setVisibility(View.INVISIBLE);
            return;
        }
        float d = getResources().getDisplayMetrics().density;
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
            Math.round((float) w * d), Math.round((float) h * d));
        lp.leftMargin = Math.round((float) x * d);
        lp.topMargin = Math.round((float) y * d);
        quotexPanel.setLayoutParams(lp);
        quotexPanel.setVisibility(View.VISIBLE);
    }

    private void copyCaptureLog() {
        StringBuilder sb = new StringBuilder();
        synchronized (capLog) { for (String line : capLog) sb.append(line).append('\n'); }
        if (sb.length() == 0) {
            Toast.makeText(this, "لا توجد بيانات ملتقطة بعد", Toast.LENGTH_SHORT).show();
            return;
        }
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        cm.setPrimaryClip(ClipData.newPlainText("shibl-capture", sb.toString()));
        Toast.makeText(this, "نُسخ السجل. ألصقه وأرسله", Toast.LENGTH_LONG).show();
    }

    @Override
    public void onBackPressed() {
        if (quotexWanted && quotexView != null && quotexView.canGoBack()) {
            quotexView.goBack();
            return;
        }

        if (shiblView != null && shiblView.canGoBack()) {
            shiblView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onPause() {
        if (shiblView != null) shiblView.onPause();
        if (quotexView != null) quotexView.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (shiblView != null) shiblView.onResume();
        if (quotexView != null) quotexView.onResume();
    }

    @Override
    protected void onDestroy() {
        if (quotexView != null) {
            quotexView.destroy();
            quotexView = null;
            quotexPanel = null;
        }
        if (shiblView != null) {
            shiblView.destroy();
            shiblView = null;
        }
        super.onDestroy();
    }
}
