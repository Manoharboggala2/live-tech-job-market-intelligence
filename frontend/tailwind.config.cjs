/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}"
  ],
  theme: {
    extend: {
      colors: {
        navy: "#0a1f44",
        slate: "#1e293b",
        primary: "#1e40af", // blue-800
        accent: "#fbbf24", // amber-400
      },
    },
  },
  darkMode: "class",
  plugins: [],
};
