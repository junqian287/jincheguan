import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "云车管移动端",
    short_name: "云车管",
    description: "云车管手机端入库录入",
    start_url: "/mobile",
    scope: "/",
    display: "standalone",
    background_color: "#fbfaf8",
    theme_color: "#16181d",
    orientation: "portrait",
    icons: [
      {
        src: "/icon.png",
        sizes: "any",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/apple-icon.png",
        sizes: "180x180",
        type: "image/png",
        purpose: "any",
      },
    ],
  };
}
