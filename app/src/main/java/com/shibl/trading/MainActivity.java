package com.shibl.trading;

import android.net.Uri;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.util.DisplayMetrics;
public class MainActivity extends Activity {
    private LinearLayout root;
    private WebView shiblView;
    private WebView quotexView;
    private LinearLayout quotexPanel;
    private boolean quotexLoaded = false;
    private boolean quotexExpanded = false;
    private TextView sizeButton;

    // Height of the small Quotex window as a share of the screen.
    private static final float SMALL_RATIO = 0.45f;
    private static final float LARGE_RATIO = 0.85f;

    private static final String SHIBL_HOME = "file:///android_asset/index.html";
    private static final String QUOTEX_HOME = "https://quotex.com/";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().setFlags(
            WindowManager.LayoutParams.FLAG_FULLSCREEN,
            WindowManager.LayoutParams.FLAG_FULLSCREEN
        );

        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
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
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);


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

        root.addView(shiblView, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f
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
            } else if ("/toggle".equals(path)) {
                if (quotexPanel != null && quotexPanel.getVisibility() == View.VISIBLE) hideQuotex();
                else showQuotex();
            }
            return true;
        }

        return !url.startsWith("file:///android_asset/");
    }

    private int panelHeight() {
        DisplayMetrics m = getResources().getDisplayMetrics();
        return Math.round(m.heightPixels * (quotexExpanded ? LARGE_RATIO : SMALL_RATIO));
    }

    private TextView barButton(String label, View.OnClickListener l) {
        TextView t = new TextView(this);
        t.setText(label);
        t.setTextColor(Color.WHITE);
        t.setTextSize(14);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(14), 0, dp(14), 0);
        t.setOnClickListener(l);
        return t;
    }

    /** Builds the small Quotex window once. Nothing is created or loaded until the user asks for it. */
    private void buildQuotexPanel() {
        quotexPanel = new LinearLayout(this);
        quotexPanel.setOrientation(LinearLayout.VERTICAL);
        quotexPanel.setBackgroundColor(Color.rgb(10, 10, 10));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(Color.rgb(25, 25, 25));

        TextView title = new TextView(this);
        title.setText("Quotex");
        title.setTextColor(Color.rgb(212, 175, 55));
        title.setTextSize(14);
        title.setPadding(dp(14), 0, dp(8), 0);
        bar.addView(title, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1f));

        bar.addView(barButton("\u27F3", v -> { if (quotexView != null) quotexView.reload(); }),
            new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT));
        sizeButton = barButton("\u2922", v -> toggleQuotexSize());
        bar.addView(sizeButton,
            new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT));
        bar.addView(barButton("\u2715", v -> hideQuotex()),
            new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT));

        quotexPanel.addView(bar, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(40)));

        quotexView = new WebView(this);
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

        quotexPanel.addView(quotexView, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        // Below the SHIBL view: the bot keeps running above, Quotex sits in the small window.
        root.addView(quotexPanel, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, panelHeight()));
    }

    private void showQuotex() {
        if (quotexPanel == null) buildQuotexPanel();
        quotexPanel.setVisibility(View.VISIBLE);
        applyPanelHeight();
        if (quotexView != null) quotexView.onResume();
        // Load once. Hiding and re-showing keeps the page and the login session alive.
        if (!quotexLoaded && quotexView != null) {
            quotexLoaded = true;
            quotexView.loadUrl(QUOTEX_HOME);
        }
    }

    /** Hides the window without destroying it, so the Quotex login is not lost. */
    private void hideQuotex() {
        if (quotexPanel != null) {
            quotexPanel.setVisibility(View.GONE);
            CookieManager.getInstance().flush();
        }
    }

    private void toggleQuotexSize() {
        quotexExpanded = !quotexExpanded;
        applyPanelHeight();
    }

    private void applyPanelHeight() {
        if (quotexPanel == null) return;
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) quotexPanel.getLayoutParams();
        lp.height = panelHeight();
        quotexPanel.setLayoutParams(lp);
        if (sizeButton != null) sizeButton.setText(quotexExpanded ? "\u2921" : "\u2922");
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    public void onBackPressed() {
        if (quotexPanel != null && quotexPanel.getVisibility() == View.VISIBLE && quotexView != null) {
            if (quotexView.canGoBack()) quotexView.goBack();
            else hideQuotex();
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
