import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0b1220",
        panel: "#121b2e",
        accent: "#4cc9a8",
        danger: "#ef6a6a",
        warn: "#f2c14e",
      },
    },
  },
  plugins: [],
};
export default config;
