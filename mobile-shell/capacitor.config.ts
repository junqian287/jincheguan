import type { CapacitorConfig } from "@capacitor/cli";

const defaultServerUrl = "http://localhost:3100";
const serverUrl = process.env.JCG_MOBILE_SERVER_URL || defaultServerUrl;
const allowCleartext = serverUrl.startsWith("http://");

const config: CapacitorConfig = {
  appId: "com.jincheguan.mobile",
  appName: "云车管",
  webDir: "www",
  server: {
    url: `${serverUrl.replace(/\/$/, "")}/mobile-app`,
    cleartext: allowCleartext,
    androidScheme: allowCleartext ? "http" : "https",
  },
  android: {
    allowMixedContent: false,
    captureInput: true,
    webContentsDebuggingEnabled: true,
  },
  plugins: {
    SplashScreen: {
      launchAutoHide: true,
      backgroundColor: "#F7F4EE",
      androidSplashResourceName: "splash",
      showSpinner: false,
    },
  },
};

export default config;
