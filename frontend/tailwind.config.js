export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0e1726",     // text + dark panels
        night: "#0b1220",   // sidebar
        paper: "#f1f4f9",   // page background
        pilot: "#2f5bff",   // brand blue
        signal: "#c27700",  // amber (warnings, weak topics)
        go: "#12b76a",      // success
        alert: "#d92d20",   // errors
      },
      fontFamily: { sans: ["'DM Sans'", "system-ui", "sans-serif"], display: ["Sora", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
