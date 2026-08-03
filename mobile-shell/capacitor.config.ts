import type { CapacitorConfig } from "@capacitor/cli";

const defaultServerUrl = "https://comebike-erp.com";
const serverUrl = process.env.JCG_MOBILE_SERVER_URL || defaultServerUrl;
const allowCleartext = serverUrl.startsWith("http://");
const releaseBuild = process.env.JCG_MOBILE_BUILD_TYPE === "release";

const config: CapacitorConfig = {
  appId: "com.jincheguan.mobile",
  appName: "云车管",
  webDir: "www",
  server: {
    url: `${serverUrl.replace(/\/$/, "")}/mobile-app`,
    cleartext: allowCleartext,
    androidScheme: allowCleartext ? "http" : "https",
    errorPath: "offline.html",
  },
  android: {
    allowMixedContent: false,
    captureInput: true,
    webContentsDebuggingEnabled: !releaseBuild,
  },
  plugins: {
    SplashScreen: {
      launchAutoHide: true,
      launchShowDuration: 900,
      backgroundColor: "#F7F8FB",
      androidSplashResourceName: "splash",
      showSpinner: false,
    },
  },
};

export default config;
