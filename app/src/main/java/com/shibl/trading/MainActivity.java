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
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
public class MainActivity extends Activity {
    private FrameLayout root;
    private WebView shiblView;
    private WebView quotexView;
    private LinearLayout quotexPanel;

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

        root = new FrameLayout(this);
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
            if ("/open".equals(uri.getPath())) {
                showQuotex();
            } else if ("/close".equals(uri.getPath())) {
                hideQuotex();
            }
            return true;
        }

        return !url.startsWith("file:///android_asset/");
    }

    private void showQuotex() {
        if (quotexPanel != null) {
            quotexPanel.setVisibility(View.VISIBLE);
            return;
        }

        quotexPanel = new LinearLayout(this);
        quotexPanel.setOrientation(LinearLayout.VERTICAL);
        quotexPanel.setBackgroundColor(Color.rgb(10, 10, 10));

        TextView closeButton = new TextView(this);
        closeButton.setText("‹   العودة إلى شبل التداول");
        closeButton.setTextColor(Color.WHITE);
        closeButton.setTextSize(16);
        closeButton.setGravity(Gravity.CENTER_VERTICAL);
        closeButton.setPadding(dp(18), 0, dp(18), 0);
        closeButton.setBackgroundColor(Color.rgb(25, 25, 25));
        closeButton.setOnClickListener(v -> hideQuotex());

        quotexPanel.addView(closeButton, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(52)
        ));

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
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1
        ));

        root.addView(quotexPanel, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.MATCH_PARENT
        ));

        quotexView.loadUrl(QUOTEX_HOME);
    }

    private void hideQuotex() {
        if (quotexPanel != null) {
            root.removeView(quotexPanel);
            quotexPanel = null;
            quotexView = null;
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    public void onBackPressed() {
        if (quotexView != null) {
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
        hideQuotex();
        if (shiblView != null) {
            shiblView.destroy();
            shiblView = null;
        }
        super.onDestroy();
    }
}
