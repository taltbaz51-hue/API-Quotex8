package com.shibl.trading;

import android.app.Activity;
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
import androidx.webkit.WebViewAssetLoader;
import androidx.webkit.WebViewClientCompat;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;



public class MainActivity extends Activity {
    private FrameLayout root;
    private WebView shiblView;
    private WebViewAssetLoader assetLoader;
    private WebView quotexView;
    private FrameLayout quotexPanel;
    private boolean quotexLoaded = false;
    private boolean quotexWanted = false;

    private static final String SHIBL_HOME = "https://appassets.androidplatform.net/assets/index.html";
    private static final String QUOTEX_HOME = "https://quotex.com/";

    /** Exposed to the bundled SHIBL page only (file:///android_asset): places the Quotex window inside its box. */
    // Visual only: show the pair the bot is watching inside the platform. Orders do not depend on this.
    // Only exact pair labels and the pair selector are ever clicked, never trade buttons.
    private void switchQuotexPair(String symbol) {
        if (quotexView == null || symbol == null || !symbol.matches("(?i)[a-z]{6}(_otc)?")) return;
        String name = symbol.substring(0, 3).toUpperCase(java.util.Locale.ROOT) + "/" + symbol.substring(3, 6).toUpperCase(java.util.Locale.ROOT);
        String script = (
            "(function(){var T=__T__,OTC=__O__;window.__shiblPair='wait';\n" +
            "function seen(e){return e&&e.offsetParent!==null;}\n" +
            "function norm(e){return (e.textContent||'').replace(/\\s+/g,' ').trim().toUpperCase();}\n" +
            "function find(f){return Array.from(document.querySelectorAll('button,div,span,a,li,td')).filter(function(e){return seen(e)&&e.children.length<3&&f(norm(e));})[0];}\n" +
            "var open=document.querySelector('.asset-select__button')||find(function(t){return /^[A-Z]{3}\\/[A-Z]{3}( \\(OTC\\))?( \\d+%)?$/.test(t);});\n" +
            "if(!open){window.__shiblPair='fail';return;}\n" +
            "open.click();\n" +
            "setTimeout(function(){\n" +
            "var box=Array.from(document.querySelectorAll('input')).filter(function(i){return seen(i)&&/search|بحث/i.test(i.placeholder+' '+i.className+' '+i.type);})[0];\n" +
            "if(box){Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(box,T);box.dispatchEvent(new Event('input',{bubbles:true}));}\n" +
            "setTimeout(function(){\n" +
            "var want=T+(OTC?' (OTC)':'');\n" +
            "var row=find(function(t){return t===want;});\n" +
            "if(row){row.click();window.__shiblPair='ok';}else{window.__shiblPair='fail';}\n" +
            "},900);},700);})();\n")
            .replace("__T__", "'" + name + "'").replace("__O__", String.valueOf(symbol.length() > 6));
        quotexView.evaluateJavascript(script, null);
        quotexView.postDelayed(() -> quotexView.evaluateJavascript("window.__shiblPair", value -> {
            if (!"\"ok\"".equals(value)) {
                Toast.makeText(MainActivity.this, "تعذر تبديل الزوج في المنصة: " + name, Toast.LENGTH_SHORT).show();
            }
        }), 2500);
    }

    private class HostBridge {
        @JavascriptInterface
        public void switchPair(final String symbol) { runOnUiThread(() -> switchQuotexPair(symbol)); }

        @JavascriptInterface
        public void show() { runOnUiThread(() -> showQuotex()); }

        @JavascriptInterface
        public void hide() { runOnUiThread(() -> hideQuotex()); }

        @JavascriptInterface
        public void place(final double x, final double y, final double w, final double h, final boolean visible) {
            runOnUiThread(() -> placeQuotex(x, y, w, h, visible));
        }

        @JavascriptInterface
        public void copyCapture() {
            runOnUiThread(() -> Toast.makeText(MainActivity.this,
                "تسجيل بيانات الشبكة معطّل لحماية الجلسة", Toast.LENGTH_SHORT).show());
        }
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
        assetLoader = new WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
            .build();
        shiblView = new WebView(this);

        WebSettings settings = shiblView.getSettings();
        settings.setUserAgentString(settings.getUserAgentString() + " SHIBL_ANDROID");
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setLoadsImagesAutomatically(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        // The SHIBL page is a local file and must be able to call the Termux/Render server.
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);

        shiblView.addJavascriptInterface(new HostBridge(), "ShiblHost");

        shiblView.setWebViewClient(new WebViewClientCompat() {
            @Override
            public android.webkit.WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return assetLoader.shouldInterceptRequest(request.getUrl());
            }

            @Override
            public android.webkit.WebResourceResponse shouldInterceptRequest(WebView view, String url) {
                return assetLoader.shouldInterceptRequest(Uri.parse(url));
            }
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

        if ("https".equals(uri.getScheme()) &&
            "appassets.androidplatform.net".equals(uri.getHost()) &&
            uri.getPath() != null && uri.getPath().startsWith("/assets/")) {
            return false;
        }
        return true;
    }

    /** Builds the Quotex view once. Nothing is created or loaded until the user connects to the server. */
    private void buildQuotex() {
        quotexPanel = new FrameLayout(this);
        quotexPanel.setBackgroundColor(Color.rgb(10, 10, 10));
        quotexPanel.setVisibility(View.INVISIBLE);

        quotexView = new WebView(this);
        quotexView.setBackgroundColor(Color.rgb(10, 10, 10));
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
        quotexPanel.setElevation(20f);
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

    /** Places the native Quotex WebView over the visible SHIBL platform area. */
    private void placeQuotex(double x, double y, double w, double h, boolean visible) {
        if (quotexPanel == null || root == null) return;

        if (!quotexWanted || !visible || w < 40 || h < 40) {
            quotexPanel.setVisibility(View.INVISIBLE);
            return;
        }

        int rootW = root.getWidth();
        int rootH = root.getHeight();

        if (rootW <= 0 || rootH <= 0) {
            quotexPanel.setVisibility(View.INVISIBLE);
            return;
        }

        float d = getResources().getDisplayMetrics().density;

        int left = Math.max(0, Math.round((float) x * d));
        int top = Math.max(0, Math.round((float) y * d));
        int right = Math.min(rootW, Math.round((float) (x + w) * d));
        int bottom = Math.min(rootH, Math.round((float) (y + h) * d));

        if (right <= left || bottom <= top) {
            quotexPanel.setVisibility(View.INVISIBLE);
            return;
        }

        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
            right - left, bottom - top
        );
        lp.leftMargin = left;
        lp.topMargin = top;

        quotexPanel.setLayoutParams(lp);
        quotexPanel.bringToFront();
        quotexPanel.setVisibility(View.VISIBLE);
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
