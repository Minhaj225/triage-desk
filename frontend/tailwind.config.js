/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "media",
  theme: {
    extend: {
      colors: {
        paper: "#F2EFE7",
        surface: "#FBF9F3",
        ink: "#171612",
        muted: "#6E695E",
        line: "#D8D1C3",
        accent: "#B8431B",
        "accent-soft": "#F3DCCF",
        graphite: "#0D0E0C",
        coal: "#161714",
        bone: "#F2EEE4",
        ash: "#A49E91",
        edge: "#2C2D27",
      },
      fontFamily: {
        display: ['"Outfit Variable"', "Outfit", "ui-sans-serif", "sans-serif"],
        sans: ['"Geist Variable"', "Geist", "ui-sans-serif", "sans-serif"],
        mono: ['"Geist Mono Variable"', '"Geist Mono"', "ui-monospace", "monospace"],
      },
      letterSpacing: {
        tightest: "-0.045em",
      },
      transitionTimingFunction: {
        editorial: "cubic-bezier(0.22, 1, 0.36, 1)",
      },
      keyframes: {
        "pulse-dot": {
          "0%, 100%": { opacity: "1", transform: "scale(1)" },
          "50%": { opacity: "0.35", transform: "scale(0.82)" },
        },
        "fade-up": {
          from: { opacity: "0", transform: "translateY(10px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        "pulse-dot": "pulse-dot 2.4s ease-in-out infinite",
        "fade-up": "fade-up 0.5s cubic-bezier(0.22, 1, 0.36, 1) both",
      },
    },
  },
  plugins: [],
};
